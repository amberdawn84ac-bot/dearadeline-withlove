"""
Onboarding API — /api/onboarding

Student profile CRUD for onboarding and settings updates.

GET  /api/onboarding            — Fetch current student profile (authenticated)
POST /api/onboarding            — Complete initial onboarding (first-time setup)
PATCH /api/onboarding           — Update student profile from Settings page
"""
import logging
import re
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, field_validator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


# US States for validation (alphabetical)
_VALID_STATES = {
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut",
    "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa",
    "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan",
    "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
    "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio",
    "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota",
    "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia",
    "Wisconsin", "Wyoming", "District of Columbia"
}


async def _get_conn():
    """Get a PostgreSQL connection."""
    from app.config import get_db_conn
    return await get_db_conn()


def _get_user_id_from_auth(authorization: Optional[str]) -> str:
    """
    Extract user ID from Authorization Bearer token.
    Delegates to the shared middleware for JWT verification.
    """
    from app.api.middleware import get_current_user_id
    return get_current_user_id(authorization=authorization)


def _get_auth_claims(authorization: Optional[str]) -> tuple[str, str]:
    """Returns (user_id, email) from Authorization Bearer token."""
    from app.api.middleware import get_auth_claims
    return get_auth_claims(authorization)


# ── Pydantic models ──────────────────────────────────────────────────────────

class UserProfile(BaseModel):
    """Student profile response model."""
    id: str
    name: str
    gradeLevel: str
    mathLevel: Optional[int] = None
    elaLevel: Optional[int] = None
    scienceLevel: Optional[int] = None
    historyLevel: Optional[int] = None
    interests: list[str]
    learningStyle: Optional[str] = None
    pacingMultiplier: float = 1.0
    state: Optional[str] = None
    targetGraduationYear: Optional[int] = None
    onboardingComplete: bool = False
    coppaVerified: bool = False
    requiresCoppaVerification: bool = False


class OnboardingResponse(BaseModel):
    """Response wrapper for onboarding endpoints."""
    ok: bool
    user: UserProfile


def _requires_coppa_verification(row) -> bool:
    """Consent follows the durable account record, never an editable grade."""
    return row["role"] == "STUDENT" and not row["coppaVerified"]


# Only an untouched legacy Supabase onboarding shell may initialize guardian
# contact. A pending token, established contact, family link, PIN identity, or
# completed onboarding means the learner cannot redirect guardian verification.
# This predicate is evaluated against the locked conflicting row by PostgreSQL;
# a separate preflight read would race guardian approval or another onboarding.
_INITIAL_GUARDIAN_CONTACT = """
    NOT "User"."onboardingComplete"
    AND NOT "User"."coppaVerified"
    AND "User"."parentId" IS NULL
    AND "User"."username" IS NULL
    AND "User"."pinHash" IS NULL
    AND NULLIF(BTRIM("User"."parentName"), '') IS NULL
    AND NULLIF(BTRIM("User"."parentEmail"), '') IS NULL
    AND "User"."coppaPendingToken" IS NULL
    AND "User"."coppaTokenExpiresAt" IS NULL
"""


class OnboardingRequest(BaseModel):
    """Initial onboarding request (POST)."""
    name: str
    gradeLevel: str
    interests: list[str]
    learningStyle: str
    state: str
    targetGraduationYear: int
    coppaConsent: bool
    parentName: str
    parentEmail: str
    inviteCode: Optional[str] = None  # required in Founder Alpha; optional once open

    @field_validator("name")
    @classmethod
    def validate_name(cls, v):
        if not v or not v.strip():
            raise ValueError("name is required")
        if len(v) > 200:
            raise ValueError("name must be <= 200 characters")
        return v.strip()

    @field_validator("gradeLevel")
    @classmethod
    def validate_grade(cls, v):
        valid_grades = ["K"] + [str(i) for i in range(1, 13)]
        if v not in valid_grades:
            raise ValueError("gradeLevel must be K or 1-12")
        return v

    @field_validator("learningStyle")
    @classmethod
    def validate_learning_style(cls, v):
        if v not in ["EXPEDITION", "CLASSIC"]:
            raise ValueError("learningStyle must be EXPEDITION or CLASSIC")
        return v

    @field_validator("state")
    @classmethod
    def validate_state(cls, v):
        if v not in _VALID_STATES:
            raise ValueError(f"'{v}' is not a valid US state")
        return v

    @field_validator("targetGraduationYear")
    @classmethod
    def validate_year(cls, v):
        current_year = datetime.now().year
        if v < current_year or v > current_year + 20:
            raise ValueError(f"targetGraduationYear must be between {current_year} and {current_year + 20}")
        return v

    @field_validator("interests")
    @classmethod
    def validate_interests(cls, v):
        if not v or len(v) == 0:
            raise ValueError("interests must include at least one item")
        if any(not isinstance(s, str) or not s.strip() for s in v):
            raise ValueError("interests must be non-empty strings")
        return v

    @field_validator("coppaConsent")
    @classmethod
    def validate_coppa(cls, v):
        if not v:
            raise ValueError("coppaConsent must be true")
        return v

    @field_validator("parentName")
    @classmethod
    def validate_parent_name(cls, v):
        v = v.strip()
        if not v or len(v) > 100:
            raise ValueError("A parent or guardian name (up to 100 characters) is required")
        return v

    @field_validator("parentEmail")
    @classmethod
    def validate_parent_email(cls, v):
        v = v.strip().lower()
        if len(v) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", v):
            raise ValueError("A valid parent or guardian email is required")
        return v


class SettingsUpdateRequest(BaseModel):
    """Settings update request (all fields optional, PATCH)."""
    gradeLevel: Optional[str] = None
    mathLevel: Optional[int] = None
    elaLevel: Optional[int] = None
    scienceLevel: Optional[int] = None
    historyLevel: Optional[int] = None
    interests: Optional[list[str]] = None
    learningStyle: Optional[str] = None
    pacingMultiplier: Optional[float] = None
    state: Optional[str] = None
    targetGraduationYear: Optional[int] = None

    @field_validator("gradeLevel", mode="before")
    @classmethod
    def validate_grade(cls, v):
        if v is None:
            return v
        valid_grades = ["K"] + [str(i) for i in range(1, 13)]
        if not isinstance(v, str) or v not in valid_grades:
            raise ValueError("gradeLevel must be K or 1-12")
        return v

    @field_validator("learningStyle", mode="before")
    @classmethod
    def validate_learning_style(cls, v):
        if v is None:
            return v
        if not isinstance(v, str) or v not in ["EXPEDITION", "CLASSIC"]:
            raise ValueError("learningStyle must be EXPEDITION or CLASSIC")
        return v

    @field_validator("state", mode="before")
    @classmethod
    def validate_state(cls, v):
        if v is None:
            return v
        if not isinstance(v, str) or v not in _VALID_STATES:
            raise ValueError(f"'{v}' is not a valid US state")
        return v

    @field_validator("targetGraduationYear", mode="before")
    @classmethod
    def validate_year(cls, v):
        if v is None:
            return v
        current_year = datetime.now().year
        if type(v) is not int or v < current_year or v > current_year + 20:
            raise ValueError(f"targetGraduationYear must be between {current_year} and {current_year + 20}")
        return v

    @field_validator("interests", mode="before")
    @classmethod
    def validate_interests(cls, v):
        if v is None:
            return v
        if not isinstance(v, list) or not v:
            raise ValueError("interests must include at least one item")
        if any(not isinstance(s, str) or not s.strip() for s in v):
            raise ValueError("interests must be non-empty strings")
        return v

    @field_validator("mathLevel", "elaLevel", "scienceLevel", "historyLevel", mode="before")
    @classmethod
    def validate_subject_level(cls, v):
        if v is None:
            return v
        if type(v) is not int or v < 0 or v > 12:
            raise ValueError("Subject level must be 0-12 (0=K, 12=12th grade)")
        return v

    @field_validator("pacingMultiplier", mode="before")
    @classmethod
    def validate_pacing(cls, v):
        if v is None:
            return v
        valid = [1.0, 1.25, 1.5, 2.0]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v not in valid:
            raise ValueError(f"pacingMultiplier must be one of {valid}")
        return v


# ── Routes ───────────────────────────────────────────────────────────────────

@router.get("", response_model=OnboardingResponse)
@router.get("/", response_model=OnboardingResponse, include_in_schema=False)
async def get_onboarding(authorization: Optional[str] = Header(None)):
    """
    Fetch current student profile (used by Settings page on load).

    Requires Authorization Bearer token.

    Returns:
    - 200: User profile with all fields
    - 401: Missing or invalid Authorization header
    - 404: User not found
    - 500: Database error
    """
    user_id = _get_user_id_from_auth(authorization)

    try:
        conn = await _get_conn()
    except Exception as e:
        logger.exception("[GET /api/onboarding] DB connection failed")
        raise HTTPException(status_code=500, detail=f"Database connection failed: {e}")
    try:
        row = await conn.fetchrow(
            """
            SELECT
                "id", "name", "gradeLevel",
                "mathLevel", "elaLevel", "scienceLevel", "historyLevel",
                "interests", "learningStyle", "pacingMultiplier",
                "state", "targetGraduationYear", "onboardingComplete",
                "coppaVerified", role
            FROM "User"
            WHERE "id" = $1
            """,
            user_id,
        )
    except Exception as e:
        logger.exception("[GET /api/onboarding] DB error")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="User not found")

    # Convert interests array (PostgreSQL array type) to Python list
    interests = list(row["interests"]) if row["interests"] else []

    grade = row["gradeLevel"] or ""
    user_profile = UserProfile(
        id=str(row["id"]),
        name=row["name"],
        gradeLevel=grade,
        mathLevel=row["mathLevel"],
        elaLevel=row["elaLevel"],
        scienceLevel=row["scienceLevel"],
        historyLevel=row["historyLevel"],
        interests=interests,
        learningStyle=row["learningStyle"],
        pacingMultiplier=row["pacingMultiplier"] or 1.0,
        state=row["state"],
        targetGraduationYear=row["targetGraduationYear"],
        onboardingComplete=row["onboardingComplete"],
        coppaVerified=row["coppaVerified"],
        requiresCoppaVerification=_requires_coppa_verification(row),
    )

    logger.info(f"[GET /api/onboarding] Fetched profile for user {user_id}")

    return OnboardingResponse(ok=True, user=user_profile)


@router.post("", response_model=OnboardingResponse, status_code=201)
@router.post("/", response_model=OnboardingResponse, status_code=201, include_in_schema=False)
async def post_onboarding(
    request: OnboardingRequest,
    authorization: Optional[str] = Header(None),
):
    """
    Complete initial onboarding (first-time setup after signup).

    Validates onboarding fields and the learner's acknowledgment, then
    creates/updates the User record with onboardingComplete = true.
    This endpoint cannot approve parental consent or overwrite existing
    guardian contact.

    Request body must include:
    - name: student name (required)
    - gradeLevel: K or 1-12 (required)
    - interests: array with at least 1 item (required)
    - learningStyle: EXPEDITION or CLASSIC (required)
    - state: valid US state name (required)
    - targetGraduationYear: 4-digit year in reasonable range (required)
    - coppaConsent: acknowledgment must be true, not guardian approval

    Returns:
    - 201: User profile with onboardingComplete = true
    - 400: Validation error
    - 500: Database error
    """
    user_id, email = _get_auth_claims(authorization)
    try:
        conn = await _get_conn()
    except Exception as e:
        logger.exception("[POST /api/onboarding] DB connection failed")
        raise HTTPException(status_code=500, detail=f"Database connection failed: {e}")
    try:
        async with conn.transaction():
            if request.inviteCode:
                code_row = await conn.fetchrow(
                    'SELECT id, "isUsed" FROM "InviteCode" WHERE code = $1 FOR UPDATE',
                    request.inviteCode,
                )
                if not code_row:
                    raise HTTPException(status_code=400, detail="Invalid invite code.")
                if code_row["isUsed"]:
                    raise HTTPException(status_code=403, detail="This invite code has already been used.")

            # This legacy authenticated flow has no age-band evidence. A chosen
            # learning grade and a learner checkbox cannot grant consent. A new
            # legacy account stays pending; existing verification is immutable
            # here (the guardian-approval and parent-provisioning paths own it).
            row = await conn.fetchrow(
                f"""
                INSERT INTO "User" (
                    "id", "name", "email", "role", "gradeLevel", "interests", "learningStyle",
                    "state", "targetGraduationYear", "onboardingComplete",
                    "parentName", "parentEmail", "coppaVerified", "updatedAt"
                )
                VALUES ($1, $2, $3, 'STUDENT', $4, $5::text[], $6, $7, $8, true, $9, $10, false, NOW())
                ON CONFLICT ("id") DO UPDATE SET
                    "name" = EXCLUDED."name",
                    "gradeLevel" = EXCLUDED."gradeLevel",
                    "interests" = EXCLUDED."interests",
                    "learningStyle" = EXCLUDED."learningStyle",
                    "state" = EXCLUDED."state",
                    "targetGraduationYear" = EXCLUDED."targetGraduationYear",
                    "onboardingComplete" = true,
                    "parentName" = CASE WHEN {_INITIAL_GUARDIAN_CONTACT}
                        THEN EXCLUDED."parentName" ELSE "User"."parentName" END,
                    "parentEmail" = CASE WHEN {_INITIAL_GUARDIAN_CONTACT}
                        THEN EXCLUDED."parentEmail" ELSE "User"."parentEmail" END,
                    "updatedAt" = NOW()
                WHERE "User".role = 'STUDENT'
                RETURNING
                    "id", "name", "gradeLevel",
                    "mathLevel", "elaLevel", "scienceLevel", "historyLevel",
                    "interests", "learningStyle", "pacingMultiplier",
                    "state", "targetGraduationYear", "onboardingComplete",
                    "coppaVerified", role
                """,
                user_id, request.name, email, request.gradeLevel, request.interests,
                request.learningStyle, request.state, request.targetGraduationYear,
                request.parentName, request.parentEmail,
            )
            if not row:
                raise HTTPException(status_code=403, detail="Learner onboarding requires a learner account.")

            if request.inviteCode:
                await conn.execute(
                    'UPDATE "InviteCode" SET "isUsed" = true, "claimedByEmail" = $1 WHERE code = $2',
                    email, request.inviteCode,
                )
                # Grant STUDENT tier for all invite-code users — no Stripe required
                await conn.execute(
                    """
                    INSERT INTO "Subscription" ("id", "userId", "tier", "status", "createdAt", "updatedAt")
                    VALUES (gen_random_uuid()::text, $1, 'STUDENT', 'ACTIVE', NOW(), NOW())
                    ON CONFLICT ("userId") DO NOTHING
                    """,
                    user_id,
                )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[POST /api/onboarding] DB error")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await conn.close()

    interests = list(row["interests"]) if row["interests"] else []

    user_profile = UserProfile(
        id=str(row["id"]),
        name=row["name"],
        gradeLevel=row["gradeLevel"],
        mathLevel=row["mathLevel"],
        elaLevel=row["elaLevel"],
        scienceLevel=row["scienceLevel"],
        historyLevel=row["historyLevel"],
        interests=interests,
        learningStyle=row["learningStyle"],
        pacingMultiplier=row["pacingMultiplier"] or 1.0,
        state=row["state"],
        targetGraduationYear=row["targetGraduationYear"],
        onboardingComplete=row["onboardingComplete"],
        coppaVerified=row["coppaVerified"],
        requiresCoppaVerification=_requires_coppa_verification(row),
    )

    logger.info(
        f"[Onboarding] User {user_id} completed onboarding: {request.name}, "
        f"grade {request.gradeLevel}, coppaVerified={row['coppaVerified']}"
    )

    return OnboardingResponse(ok=True, user=user_profile)


@router.patch("", response_model=OnboardingResponse)
@router.patch("/", response_model=OnboardingResponse, include_in_schema=False)
async def patch_onboarding(
    request: SettingsUpdateRequest,
    authorization: Optional[str] = Header(None)
):
    """
    Update student profile from Settings page (authenticated student only).

    All fields are optional. Only provided fields are updated.

    Validates each field if provided:
    - gradeLevel: K or 1-12
    - mathLevel/elaLevel/scienceLevel/historyLevel: 0-12 (0=K, null=use gradeLevel)
    - interests: array with at least 1 item
    - learningStyle: EXPEDITION or CLASSIC
    - pacingMultiplier: 1.0, 1.25, 1.5, or 2.0
    - state: valid US state
    - targetGraduationYear: 4 digits, reasonable range

    Future: Clear any cached journey plan or learning state (Adeline must
    recompute with new profile) when cache table is implemented.

    Returns:
    - 200: Updated user profile
    - 400: Validation error
    - 401: Missing or invalid Authorization header
    - 404: User not found
    - 500: Database error
    """
    user_id = _get_user_id_from_auth(authorization)

    conn = await _get_conn()
    try:
        # Build dynamic UPDATE query with only non-null fields
        updates = []
        params = [user_id]
        param_index = 2

        if request.gradeLevel is not None:
            updates.append(f'"gradeLevel" = ${param_index}')
            params.append(request.gradeLevel)
            param_index += 1

        if request.mathLevel is not None:
            updates.append(f'"mathLevel" = ${param_index}')
            params.append(request.mathLevel)
            param_index += 1

        if request.elaLevel is not None:
            updates.append(f'"elaLevel" = ${param_index}')
            params.append(request.elaLevel)
            param_index += 1

        if request.scienceLevel is not None:
            updates.append(f'"scienceLevel" = ${param_index}')
            params.append(request.scienceLevel)
            param_index += 1

        if request.historyLevel is not None:
            updates.append(f'"historyLevel" = ${param_index}')
            params.append(request.historyLevel)
            param_index += 1

        if request.interests is not None:
            updates.append(f'"interests" = ${param_index}::text[]')
            params.append(request.interests)
            param_index += 1

        if request.learningStyle is not None:
            updates.append(f'"learningStyle" = ${param_index}')
            params.append(request.learningStyle)
            param_index += 1

        if request.pacingMultiplier is not None:
            updates.append(f'"pacingMultiplier" = ${param_index}')
            params.append(request.pacingMultiplier)
            param_index += 1

        if request.state is not None:
            updates.append(f'"state" = ${param_index}')
            params.append(request.state)
            param_index += 1

        if request.targetGraduationYear is not None:
            updates.append(f'"targetGraduationYear" = ${param_index}')
            params.append(request.targetGraduationYear)
            param_index += 1

        # Always update timestamp
        updates.append('"updatedAt" = NOW()')

        if updates:
            # Build and execute UPDATE with dynamic fields
            update_query = f"""
                UPDATE "User"
                SET {', '.join(updates)}
                WHERE "id" = $1
                RETURNING
                    "id", "name", "gradeLevel",
                    "mathLevel", "elaLevel", "scienceLevel", "historyLevel",
                    "interests", "learningStyle", "pacingMultiplier",
                    "state", "targetGraduationYear", "onboardingComplete",
                    "coppaVerified", role
            """
            row = await conn.fetchrow(update_query, *params)
        else:
            # No fields to update, just fetch current profile
            row = await conn.fetchrow(
                """
                SELECT
                    "id", "name", "gradeLevel",
                    "mathLevel", "elaLevel", "scienceLevel", "historyLevel",
                    "interests", "learningStyle", "pacingMultiplier",
                    "state", "targetGraduationYear", "onboardingComplete",
                    "coppaVerified", role
                FROM "User"
                WHERE "id" = $1
                """,
                user_id,
            )

    except Exception as e:
        logger.exception("[PATCH /api/onboarding] DB error")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="User not found")

    # Convert interests array (PostgreSQL array type) to Python list
    interests = list(row["interests"]) if row["interests"] else []

    user_profile = UserProfile(
        id=str(row["id"]),
        name=row["name"],
        gradeLevel=row["gradeLevel"],
        mathLevel=row["mathLevel"],
        elaLevel=row["elaLevel"],
        scienceLevel=row["scienceLevel"],
        historyLevel=row["historyLevel"],
        interests=interests,
        learningStyle=row["learningStyle"],
        pacingMultiplier=row["pacingMultiplier"] or 1.0,
        state=row["state"],
        targetGraduationYear=row["targetGraduationYear"],
        onboardingComplete=row["onboardingComplete"],
        coppaVerified=row["coppaVerified"],
        requiresCoppaVerification=_requires_coppa_verification(row),
    )

    logger.info(f"[PATCH /api/onboarding] User {user_id} updated profile")

    return OnboardingResponse(ok=True, user=user_profile)

