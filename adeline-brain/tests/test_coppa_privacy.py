"""Child-consent security boundaries."""
import hashlib
import asyncio
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app


client = TestClient(app)
RAW_TOKEN = "a" * 64
APPROVAL = {"token": RAW_TOKEN, "consent": True, "privacyNoticeVersion": "2026-08-23"}
RELAY_SECRET = "test-consent-relay-not-production-0001"
RELAY_HEADERS = {"X-Adeline-Consent-Relay": RELAY_SECRET}


def test_student_cannot_create_consent_token_for_another_learner():
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY_SECRET}),
        patch("app.api.coppa.get_current_user_id", return_value="student-1"),
    ):
        response = client.post("/api/coppa/token", headers=RELAY_HEADERS, json={
            "studentId": "student-2",
            "token": RAW_TOKEN,
            "expiresAt": (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat(),
        })
    assert response.status_code == 403


def test_pending_consent_token_is_hashed_at_rest():
    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": "student-1", "name": "Learner", "parentName": "Saved Guardian",
        "parentEmail": "saved@example.invalid",
    }
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY_SECRET}),
        patch("app.api.coppa.get_current_user_id", return_value="student-1"),
        patch("app.api.coppa._get_conn", new=AsyncMock(return_value=conn)),
    ):
        response = client.post("/api/coppa/token", headers=RELAY_HEADERS, json={
            "studentId": "student-1",
            "token": RAW_TOKEN,
            "expiresAt": (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat(),
            "parentEmail": "untrusted@example.invalid",
        })

    assert response.status_code == 200
    assert response.json() == {
        "ok": True, "studentName": "Learner", "parentName": "Saved Guardian",
        "parentEmail": "saved@example.invalid",
    }
    update_call = conn.fetchrow.await_args
    assert update_call.args[2] == hashlib.sha256(RAW_TOKEN.encode()).hexdigest()
    assert update_call.args[2] != RAW_TOKEN
    assert '"parentEmail"' in update_call.args[0]


def test_legacy_token_issuance_requires_trusted_relay_even_for_own_learner():
    payload = {
        "studentId": "student-1", "token": RAW_TOKEN,
        "expiresAt": (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat(),
    }
    factory = AsyncMock(side_effect=AssertionError("Untrusted issuance must not open DB"))
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY_SECRET}),
        patch("app.api.coppa.get_current_user_id", return_value="student-1"),
        patch("app.api.coppa._get_conn", new=factory),
    ):
        assert client.post("/api/coppa/token", json=payload).status_code == 403
        assert client.post("/api/coppa/token", headers={"X-Adeline-Consent-Relay": "wrong"}, json=payload).status_code == 403
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": ""}),
        patch("app.api.coppa._get_conn", new=factory),
    ):
        assert client.post("/api/coppa/token", json=payload).status_code == 503
    factory.assert_not_awaited()


def test_guardian_approval_is_audited_and_token_is_single_use():
    conn = AsyncMock()
    conn.transaction = MagicMock()
    conn.fetch.return_value = [{
        "id": "student-1",
        "name": "Learner",
        "gradeLevel": "PLACEMENT",
        "parentEmail": "Parent@Example.com",
        "coppaTokenExpiresAt": datetime.now(timezone.utc) + timedelta(hours=1),
    }]
    with patch("app.api.coppa._get_conn", new=AsyncMock(return_value=conn)):
        response = client.post("/api/coppa/verify", json=APPROVAL)

    assert response.status_code == 200
    assert "FOR UPDATE" in conn.fetch.await_args.args[0]
    assert '"coppaVerified" = false' in conn.fetch.await_args.args[0]
    assert conn.fetch.await_args.args[1] == hashlib.sha256(RAW_TOKEN.encode()).hexdigest()
    # Retain support for legacy unexpired raw-token links.
    assert conn.fetch.await_args.args[2] == RAW_TOKEN
    issued_sql = "\n".join(str(call.args[0]) for call in conn.execute.await_args_list)
    assert '"coppaPendingToken" = NULL' in issued_sql
    assert 'INSERT INTO "ChildPrivacyConsent"' in issued_sql
    assert "verified_parent_email" in issued_sql
    assert "INSERT INTO student_profiles" in issued_sql
    assert conn.execute.await_args_list[1].args[-1] == APPROVAL["privacyNoticeVersion"]


@pytest.mark.parametrize("payload", [
    {"token": RAW_TOKEN},
    {**APPROVAL, "consent": False},
    {**APPROVAL, "consent": "true"},
    {**APPROVAL, "privacyNoticeVersion": "2026-01-01"},
])
def test_approval_without_explicit_current_consent_rejected_before_database(payload):
    conn_factory = AsyncMock(side_effect=AssertionError("Invalid approval may not open a database"))
    with patch("app.api.coppa._get_conn", new=conn_factory):
        response = client.post("/api/coppa/verify", json=payload)
    assert response.status_code == 422
    conn_factory.assert_not_awaited()


@pytest.mark.parametrize("expiry", [None, datetime.now(timezone.utc) - timedelta(minutes=1)])
def test_missing_or_expired_token_cannot_activate_learner(expiry):
    conn = AsyncMock()
    conn.transaction = MagicMock()
    conn.fetch.return_value = [{
        "id": "student-pending", "name": "Learner", "gradeLevel": "PLACEMENT",
        "parentEmail": "parent@example.com", "coppaTokenExpiresAt": expiry,
    }]
    with patch("app.api.coppa._get_conn", new=AsyncMock(return_value=conn)):
        response = client.post("/api/coppa/verify", json=APPROVAL)
    assert response.status_code == 410
    conn.execute.assert_not_awaited()


def test_used_or_ambiguous_token_cannot_create_another_record():
    conn = AsyncMock()
    conn.transaction = MagicMock()
    with patch("app.api.coppa._get_conn", new=AsyncMock(return_value=conn)):
        for rows in [[], [{"id": "first"}, {"id": "second"}]]:
            conn.fetch.return_value = rows
            response = client.post("/api/coppa/verify", json=APPROVAL)
            assert response.status_code == 404
    conn.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_concurrent_approval_consumes_token_exactly_once_in_disposable_postgres(monkeypatch):
    """Real PostgreSQL row locking, not a mock of the critical concurrency behavior."""
    dsn = os.getenv("POSTGRES_DSN", "")
    parsed = urlparse(dsn)
    if not (os.getenv("ADELINE_ENV") == "test" and
            os.getenv("RUN_FAMILY_JOURNEY") == "1" and
            parsed.hostname in {"localhost", "127.0.0.1", "::1"} and
            parsed.path == "/adeline_test"):
        pytest.skip("Requires the local disposable CI PostgreSQL database")

    import asyncpg
    from app.api import coppa

    # Wrap only the arrival signal; the SELECT and lock execute against PostgreSQL.
    arrivals = 0
    both_arrived = asyncio.Event()

    class TrackingConnection:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        async def fetch(self, *args, **kwargs):
            nonlocal arrivals
            arrivals += 1
            if arrivals == 2:
                both_arrived.set()
            return await self.connection.fetch(*args, **kwargs)

    async def tracked_connection():
        return TrackingConnection(await asyncpg.connect(dsn))

    monkeypatch.setattr(coppa, "_get_conn", tracked_connection)
    student_id = str(uuid.uuid4())
    token = secrets.token_hex(32)
    parent_email = f"{student_id}@example.invalid"
    seed = await asyncpg.connect(dsn)
    try:
        await seed.execute(
            """INSERT INTO "User"
                 (id, name, email, role, interests, "gradeLevel", "coppaVerified",
                  "parentEmail", "coppaPendingToken", "coppaTokenExpiresAt", "updatedAt")
               VALUES ($1, 'Synthetic learner', $2, 'STUDENT', ARRAY[]::text[], 'PLACEMENT',
                       FALSE, $3, $4, NOW() + INTERVAL '1 hour', NOW())""",
            student_id, f"learner-{student_id}@example.invalid", parent_email,
            hashlib.sha256(token.encode()).hexdigest(),
        )
        approval = coppa.VerifyRequest(**{**APPROVAL, "token": token})
        # A failure after the account UPDATE cannot leave the learner approved
        # without its corresponding audit record and educational profile.
        class FailedAuditConnection(TrackingConnection):
            async def fetch(self, *args, **kwargs):
                return await self.connection.fetch(*args, **kwargs)

            async def execute(self, sql, *args):
                if 'INSERT INTO "ChildPrivacyConsent"' in sql:
                    raise RuntimeError("synthetic audit-write failure")
                return await self.connection.execute(sql, *args)

        async def failed_audit_connection():
            return FailedAuditConnection(await asyncpg.connect(dsn))

        monkeypatch.setattr(coppa, "_get_conn", failed_audit_connection)
        with pytest.raises(HTTPException) as failed_audit:
            await coppa.verify_token(approval)
        assert failed_audit.value.status_code == 500
        pending = await seed.fetchrow(
            'SELECT "coppaVerified", "coppaPendingToken" FROM "User" WHERE id = $1', student_id,
        )
        assert not pending["coppaVerified"] and pending["coppaPendingToken"] == hashlib.sha256(token.encode()).hexdigest()
        assert await seed.fetchval('SELECT COUNT(*) FROM "ChildPrivacyConsent" WHERE "studentId" = $1', student_id) == 0
        assert await seed.fetchval('SELECT COUNT(*) FROM student_profiles WHERE id = $1', student_id) == 0
        monkeypatch.setattr(coppa, "_get_conn", tracked_connection)

        # Hold a real row lock until both independent approval connections have
        # entered their SELECT. This deliberately overlaps the transactions,
        # rather than hoping a scheduler creates the race during gather().
        tasks = []
        try:
            async with seed.transaction():
                await seed.fetchrow('SELECT id FROM "User" WHERE id = $1 FOR UPDATE', student_id)
                tasks = [asyncio.create_task(coppa.verify_token(approval)) for _ in range(2)]
                await asyncio.wait_for(both_arrived.wait(), timeout=15)
            results = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=15)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
        assert results.count({"ok": True, "studentId": student_id}) == 1
        failures = [result for result in results if isinstance(result, HTTPException)]
        assert len(failures) == 1 and failures[0].status_code == 404
        assert await seed.fetchval(
            'SELECT COUNT(*) FROM "ChildPrivacyConsent" WHERE "studentId" = $1 AND "parentEmail" = $2', student_id, parent_email,
        ) == 1
        assert await seed.fetchval('SELECT COUNT(*) FROM student_profiles WHERE id = $1', student_id) == 1
        row = await seed.fetchrow('SELECT "coppaVerified", "coppaPendingToken", "coppaTokenExpiresAt" FROM "User" WHERE id = $1', student_id)
        assert row["coppaVerified"] and row["coppaPendingToken"] is None and row["coppaTokenExpiresAt"] is None
        with pytest.raises(HTTPException) as replay:
            await coppa.verify_token(approval)
        assert replay.value.status_code == 404
    finally:
        try:
            await seed.execute('DELETE FROM "ChildPrivacyConsent" WHERE "studentId" = $1', student_id)
            await seed.execute("DELETE FROM student_profiles WHERE id = $1", student_id)
            await seed.execute('DELETE FROM "User" WHERE id = $1', student_id)
        finally:
            await seed.close()


