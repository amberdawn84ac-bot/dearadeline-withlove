"""Legacy learner onboarding must not write durable guardian approval."""
import asyncio
import hashlib
import os
from datetime import datetime
from urllib.parse import urlparse
from uuid import uuid4
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import onboarding


def request(grade="9", parent_email="guardian@example.invalid", parent_name="Guardian"):
    return onboarding.OnboardingRequest(
        name="Synthetic learner", gradeLevel=grade, interests=["science"],
        learningStyle="EXPEDITION", state="Oklahoma",
        targetGraduationYear=datetime.now().year + 4, coppaConsent=True,
        parentName=parent_name, parentEmail=parent_email,
    )


@pytest.mark.parametrize("name,email", [
    ("", "guardian@example.invalid"), ("Guardian", ""),
    ("Guardian", "bad-email"), ("Guardian", "guardian@example.invalid\nCC: bad@example.invalid"),
])
def test_cannot_initialize_unusable_guardian_contact(name, email):
    with pytest.raises(ValidationError):
        request(parent_name=name, parent_email=email)


@pytest.mark.asyncio
@pytest.mark.parametrize("grade,verified,role,requires", [
    ("12", False, "STUDENT", True),
    ("PLACEMENT", False, "STUDENT", True),
    ("K", True, "STUDENT", False),
    ("12", True, "STUDENT", False),
    ("12", False, "PARENT", False),
])
async def test_get_and_patch_report_stored_consent(monkeypatch, grade, verified, role, requires):
    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": "fixture", "name": "Fixture", "gradeLevel": grade, "role": role,
        "mathLevel": None, "elaLevel": None, "scienceLevel": None, "historyLevel": None,
        "interests": [], "learningStyle": None, "pacingMultiplier": None,
        "state": None, "targetGraduationYear": None, "onboardingComplete": True,
        "coppaVerified": verified,
    }
    monkeypatch.setattr(onboarding, "_get_conn", AsyncMock(return_value=conn))
    monkeypatch.setattr(onboarding, "_get_user_id_from_auth", lambda _: "fixture")
    for response in (
        await onboarding.get_onboarding("Bearer test"),
        await onboarding.patch_onboarding(onboarding.SettingsUpdateRequest(gradeLevel="12"), "Bearer test"),
    ):
        assert response.user.coppaVerified is verified
        assert response.user.requiresCoppaVerification is requires
    assert '"coppaVerified", role' in conn.fetchrow.await_args.args[0]


@pytest.mark.asyncio
async def test_legacy_consent_state_and_contact_are_atomic_in_disposable_postgres(monkeypatch):
    """Exercise the actual conflict-update expressions, including concurrent submissions."""
    dsn = os.getenv("POSTGRES_DSN", "")
    db = urlparse(dsn)
    if not (
        os.getenv("ADELINE_ENV") == "test"
        and os.getenv("RUN_FAMILY_JOURNEY") == "1"
        and db.hostname in {"localhost", "127.0.0.1", "::1"}
        and db.path in {"/adeline_test", "/adeline_ci"}
    ):
        pytest.skip("Requires the local disposable CI PostgreSQL database")

    import asyncpg

    ids = {kind: str(uuid4()) for kind in (
        "pending", "verified", "family", "parent", "modern", "shell", "new", "racing",
    )}
    seed = await asyncpg.connect(dsn)
    monkeypatch.setattr(onboarding, "_get_auth_claims", lambda identity: (identity, f"{identity}@example.invalid"))
    monkeypatch.setattr(onboarding, "_get_user_id_from_auth", lambda identity: identity)

    async def connect():
        return await asyncpg.connect(dsn)

    monkeypatch.setattr(onboarding, "_get_conn", connect)

    async def create(kind, role="STUDENT", verified=False, complete=True, parent_id=None,
                     guardian=None, pending_token=None, username=None):
        identity = ids[kind]
        await seed.execute(
            """INSERT INTO "User" (
                id, name, email, role, interests, "gradeLevel", "onboardingComplete",
                "coppaVerified", "parentId", "parentName", "parentEmail", "coppaPendingToken",
                "coppaTokenExpiresAt", username, "pinHash", "updatedAt"
            ) VALUES ($1, 'Fixture', $2, $3, ARRAY[]::text[], $4, $5, $6, $7,
                $8, $9, $10, CASE WHEN $10::text IS NULL THEN NULL ELSE NOW() + INTERVAL '1 hour' END,
                $11, CASE WHEN $11::text IS NULL THEN NULL ELSE 'fixture-pin-hash' END, NOW())""",
            identity, f"{identity}@example.invalid", role, "5" if complete else None,
            complete, verified, parent_id, "Recorded guardian" if guardian else None,
            guardian, pending_token, username,
        )

    async def snapshot(kind):
        return await seed.fetchrow(
            """SELECT role, "coppaVerified", "parentName", "parentEmail", "parentId",
                 "coppaPendingToken", "coppaTokenExpiresAt", "gradeLevel", "interests", username, "pinHash"
               FROM "User" WHERE id = $1""", ids[kind],
        )

    async def submit(kind, grade="12", email="other@example.invalid"):
        return (await onboarding.post_onboarding(request(grade, email), ids[kind])).user

    original_email = "recorded-guardian@example.invalid"
    token = hashlib.sha256(uuid4().hex.encode()).hexdigest()
    try:
        await create("pending", guardian=original_email, pending_token=token)
        await create("verified", verified=True, guardian=original_email)
        await create("parent", role="PARENT", verified=True)
        await create("family", verified=True, parent_id=ids["parent"])
        await create("modern", verified=True, username="ci_" + uuid4().hex[:12])
        await create("shell", complete=False)
        await create("racing", complete=False)

        before = await snapshot("pending")
        updated = await submit("pending")
        assert updated.gradeLevel == "12" and updated.interests == ["science"]
        assert updated.requiresCoppaVerification and not updated.coppaVerified
        after = await snapshot("pending")
        for key in ("coppaVerified", "parentName", "parentEmail", "coppaPendingToken", "coppaTokenExpiresAt"):
            assert after[key] == before[key]
        patched = (await onboarding.patch_onboarding(onboarding.SettingsUpdateRequest(gradeLevel="11"), ids["pending"])).user
        read = (await onboarding.get_onboarding(ids["pending"])).user
        assert patched.requiresCoppaVerification and not patched.coppaVerified
        assert read.requiresCoppaVerification and not read.coppaVerified and read.gradeLevel == "11"

        # A verified legacy user and current age-band/PIN and family-managed
        # profiles remain active even when their learning level is Kindergarten.
        for kind in ("verified", "family", "modern"):
            old = await snapshot(kind)
            updated = await submit(kind, grade="K")
            assert updated.coppaVerified and not updated.requiresCoppaVerification
            now = await snapshot(kind)
            for key in ("coppaVerified", "parentName", "parentEmail", "parentId", "username", "pinHash"):
                assert now[key] == old[key]

        # Household owners cannot have their identity rewritten by this learner endpoint.
        old_parent = await snapshot("parent")
        with pytest.raises(HTTPException) as blocked:
            await submit("parent")
        assert blocked.value.status_code == 403
        assert await snapshot("parent") == old_parent

        # A raw legacy session has no age-band evidence even if it selects grade 12.
        for kind in ("new", "shell"):
            first = await submit(kind, email=original_email)
            assert first.requiresCoppaVerification and not first.coppaVerified
            assert (await snapshot(kind))["parentEmail"] == original_email
            assert (await submit(kind)).requiresCoppaVerification
            assert (await snapshot(kind))["parentEmail"] == original_email

        # The first committed request establishes contact; another request waits
        # on its row and may not replace it, regardless of the scheduling order.
        emails = ["first@example.invalid", "second@example.invalid"]
        outcomes = await asyncio.gather(*(submit("racing", email=email) for email in emails))
        assert all(result.requiresCoppaVerification and not result.coppaVerified for result in outcomes)
        established = (await snapshot("racing"))["parentEmail"]
        assert established in emails
        await submit("racing", email="third@example.invalid")
        assert (await snapshot("racing"))["parentEmail"] == established
    finally:
        try:
            await seed.execute('DELETE FROM "User" WHERE id = ANY($1::text[])', list(ids.values()))
        finally:
            await seed.close()
