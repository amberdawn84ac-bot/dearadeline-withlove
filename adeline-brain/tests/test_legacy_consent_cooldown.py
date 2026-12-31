"""Authenticated legacy issuance retains first-send behavior and bounds repeat sends."""
import asyncio
import hashlib
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import coppa

RELAY = "test-consent-relay-not-production-0001"
GUARDIAN = "recorded@example.invalid"


def issue(student="synthetic", token="a" * 64):
    return coppa.TokenRequest(
        studentId=student, token=token,
        expiresAt=(datetime.now(timezone.utc) + timedelta(hours=72)).isoformat(),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("cooldown", [False, True])
async def test_legacy_cooldown_returns_only_own_account_status(monkeypatch, cooldown):
    conn = AsyncMock()
    conn.fetchrow.return_value = None
    conn.fetchval.return_value = cooldown
    monkeypatch.setenv("COPPA_BRAIN_RELAY_SECRET", RELAY)
    monkeypatch.setattr(coppa, "get_current_user_id", lambda authorization: "synthetic")
    monkeypatch.setattr(coppa, "_get_conn", AsyncMock(return_value=conn))
    with pytest.raises(HTTPException) as failure:
        await coppa.store_token(issue(), authorization="Bearer synthetic", consent_relay=RELAY)
    assert failure.value.status_code == (429 if cooldown else 404)
    if cooldown:
        assert failure.value.headers == {"Retry-After": "900"}
    query, who, token_hash = conn.fetchrow.await_args.args
    assert who == "synthetic" and token_hash == hashlib.sha256(("a" * 64).encode()).hexdigest()
    assert '"coppaPendingToken" IS NULL' in query and "INTERVAL '15 minutes'" in query
    assert "INTERVAL '72 hours'" in query
    assert '"coppaVerified" = false' in query
    assert 'NULLIF(BTRIM("parentEmail"), \'\') IS NOT NULL' in query
    assert conn.fetchval.await_count == 1


@pytest.mark.asyncio
async def test_legacy_first_issuance_and_cooldown_actual_disposable_postgres(monkeypatch):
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

    student_id = str(uuid4())
    seed = await asyncpg.connect(dsn)
    barrier = asyncio.Barrier(2)
    monkeypatch.setenv("COPPA_BRAIN_RELAY_SECRET", RELAY)
    monkeypatch.setattr(coppa, "get_current_user_id", lambda authorization: student_id)

    async def connect():
        return await asyncpg.connect(dsn)

    class GatedConnection:
        def __init__(self, conn):
            self.conn = conn

        def __getattr__(self, name):
            return getattr(self.conn, name)

        async def fetchrow(self, sql, *args):
            await barrier.wait()
            return await self.conn.fetchrow(sql, *args)

    async def gated_connect():
        return GatedConnection(await connect())

    async def snapshot():
        return await seed.fetchrow(
            """SELECT "coppaPendingToken", "coppaTokenExpiresAt", "coppaVerified", "parentEmail", "parentName"
                 FROM "User" WHERE id=$1""", student_id,
        )

    async def send(token):
        return await coppa.store_token(issue(student_id, token), "Bearer synthetic", RELAY)

    try:
        await seed.execute(
            """INSERT INTO "User" (
                id, name, email, role, interests, "gradeLevel", "onboardingComplete",
                "coppaVerified", "parentName", "parentEmail", "updatedAt"
            ) VALUES ($1, 'Synthetic learner', $2, 'STUDENT', ARRAY[]::text[], 'PLACEMENT', TRUE,
                FALSE, 'Recorded guardian', $3, NOW())""",
            student_id, f"{student_id}@example.invalid", GUARDIAN,
        )
        before = await snapshot()
        assert before["coppaPendingToken"] is None and before["coppaTokenExpiresAt"] is None

        # Simultaneous first requests share one persisted token; one may send,
        # the second sees cooldown and never receives the contact.
        monkeypatch.setattr(coppa, "_get_conn", gated_connect)
        tokens = [uuid4().hex * 2, uuid4().hex * 2]
        results = await asyncio.wait_for(
            asyncio.gather(*(send(token) for token in tokens), return_exceptions=True), timeout=20,
        )
        winners = [i for i, result in enumerate(results) if isinstance(result, dict)]
        assert len(winners) == 1
        assert results[winners[0]] == {
            "ok": True, "studentName": "Synthetic learner", "parentName": "Recorded guardian", "parentEmail": GUARDIAN,
        }
        blocked = results[1 - winners[0]]
        assert isinstance(blocked, HTTPException) and blocked.status_code == 429
        assert blocked.headers == {"Retry-After": "900"}
        first = await snapshot()
        assert first["coppaPendingToken"] == hashlib.sha256(tokens[winners[0]].encode()).hexdigest()
        assert first["coppaTokenExpiresAt"] is not None
        assert first["coppaVerified"] is False and first["parentEmail"] == GUARDIAN

        monkeypatch.setattr(coppa, "_get_conn", connect)
        with pytest.raises(HTTPException) as immediate:
            await send("f" * 64)
        assert immediate.value.status_code == 429
        assert await snapshot() == first

        # Simulate a link issued more than 15 minutes ago in this isolated
        # synthetic row. Legitimate retry then succeeds and replaces the hash.
        await seed.execute(
            """UPDATE "User" SET "coppaTokenExpiresAt" = NOW() + INTERVAL '1 hour' WHERE id = $1""", student_id,
        )
        refreshed = await send("f" * 64)
        assert refreshed["ok"] is True
        after = await snapshot()
        assert after["coppaPendingToken"] == hashlib.sha256(("f" * 64).encode()).hexdigest()
        assert after["coppaVerified"] is False and after["parentEmail"] == GUARDIAN
    finally:
        try:
            await seed.execute('DELETE FROM "User" WHERE id=$1', student_id)
        finally:
            await seed.close()
