"""Synthetic, relay-only consent recovery; no provider or database calls."""
import hashlib
from unittest.mock import AsyncMock, patch

import bcrypt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.services.rate_limit import enforce_rate_limit

client = TestClient(app)
RELAY = "test-consent-relay-not-production-0001"
HEADERS = {"X-Adeline-Consent-Relay": RELAY}
RAW_TOKEN = "a" * 64
PAYLOAD = {"username": "learner_1", "pin": "1234", "parent_verification_token": RAW_TOKEN}
PIN_HASH = bcrypt.hashpw(b"1234", bcrypt.gensalt(rounds=4)).decode()
DELIVERY = {"parentEmail": "guardian@example.invalid", "parentName": "Guardian", "name": "Learner"}


def test_resend_without_relay_never_reads_database_or_rate_limit():
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY}),
        patch("app.api.student_auth.get_db_conn", new=AsyncMock()) as db,
        patch("app.api.student_auth.enforce_rate_limit", new=AsyncMock()) as limit,
    ):
        response = client.post("/auth/student/resend-consent", json=PAYLOAD)
    assert response.status_code == 403
    db.assert_not_awaited()
    limit.assert_not_awaited()


@pytest.mark.parametrize("row", [None, {"id": "pending", "pinHash": None},
                                  {"id": "pending", "pinHash": "invalid-hash"}])
def test_missing_or_invalid_credentials_never_rotate(row):
    conn = AsyncMock()
    conn.fetchrow.return_value = row
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY}),
        patch("app.api.student_auth.get_db_conn", new=AsyncMock(return_value=conn)),
        patch("app.api.student_auth.enforce_rate_limit", new=AsyncMock()) as limit,
    ):
        response = client.post("/auth/student/resend-consent", headers=HEADERS, json=PAYLOAD)
    assert response.status_code == 200
    assert response.json() == {"delivery": None}
    assert conn.fetchrow.await_count == 1
    limit.assert_awaited_once_with(
        "consent-resend", hashlib.sha256(b"learner_1").hexdigest(),
        limit=10, window_seconds=900, fail_closed=True,
    )


def test_wrong_pin_never_rotates():
    conn = AsyncMock()
    conn.fetchrow.return_value = {"id": "pending", "pinHash": PIN_HASH}
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY}),
        patch("app.api.student_auth.get_db_conn", new=AsyncMock(return_value=conn)),
        patch("app.api.student_auth.enforce_rate_limit", new=AsyncMock()),
    ):
        response = client.post("/auth/student/resend-consent", headers=HEADERS, json={**PAYLOAD, "pin": "1235"})
    assert response.json() == {"delivery": None}
    assert conn.fetchrow.await_count == 1


@pytest.mark.parametrize("delivery", [DELIVERY, None])
def test_resend_pending_only_atomic_cooldown_and_persisted_contact(delivery):
    conn = AsyncMock()
    conn.fetchrow.side_effect = [{"id": "pending", "pinHash": PIN_HASH}, delivery]
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY}),
        patch("app.api.student_auth.get_db_conn", new=AsyncMock(return_value=conn)),
        patch("app.api.student_auth.enforce_rate_limit", new=AsyncMock()),
        patch("app.api.student_auth.mint_student_token") as mint,
    ):
        response = client.post("/auth/student/resend-consent", headers=HEADERS, json={
            **PAYLOAD, "parent_email": "attacker@example.invalid", "parent_name": "attacker"
        })
    assert response.status_code == 200
    query, token_hash, user_id, pin_hash = conn.fetchrow.await_args.args
    assert "UPDATE" in query and '"coppaVerified" = FALSE' in query
    assert '"parentId" IS NULL' in query and '"pinHash" = $3' in query
    assert '"parentEmail" IS NOT NULL' in query and '"parentName" IS NOT NULL' in query
    assert "INTERVAL '72 hours'" in query and "INTERVAL '15 minutes'" in query
    assert 'RETURNING "parentEmail", "parentName", name' in query
    assert token_hash == hashlib.sha256(RAW_TOKEN.encode()).hexdigest()
    assert user_id == "pending" and pin_hash == PIN_HASH
    assert RAW_TOKEN not in response.text and "attacker" not in response.text
    expected = {"delivery": {
        "parent_email": DELIVERY["parentEmail"],
        "parent_name": DELIVERY["parentName"],
        "student_name": DELIVERY["name"],
    }} if delivery else {"delivery": None}
    assert response.json() == expected
    mint.assert_not_called()


def test_rate_limit_blocks_before_database():
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY}),
        patch("app.api.student_auth.get_db_conn", new=AsyncMock()) as db,
        patch("app.api.student_auth.enforce_rate_limit", new=AsyncMock(side_effect=HTTPException(503))),
    ):
        response = client.post("/auth/student/resend-consent", headers=HEADERS, json=PAYLOAD)
    assert response.status_code == 503
    db.assert_not_awaited()


@pytest.mark.asyncio
async def test_sensitive_rate_limit_fails_closed_on_redis_outage_without_changing_defaults():
    with patch("app.services.rate_limit.redis_client.incr", new=AsyncMock(side_effect=RuntimeError("synthetic failure"))):
        with pytest.raises(HTTPException) as result:
            await enforce_rate_limit("synthetic", "test", limit=1, fail_closed=True)
        assert result.value.status_code == 503
        # Existing callers retain their original behavior.
        await enforce_rate_limit("synthetic", "test", limit=1)



@pytest.mark.asyncio
async def test_actual_postgres_concurrency_recovery_is_pending_only(monkeypatch):
    """Two real PostgreSQL updates race; exactly one rotation may deliver."""
    import asyncio
    import os
    from urllib.parse import urlparse
    from uuid import uuid4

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
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from app.api import coppa, student_auth

    kinds = ("pending", "verified", "parent", "linked", "recent", "no_contact")
    ids = {kind: str(uuid4()) for kind in kinds}
    names = {kind: "rs_" + uuid4().hex[:16] for kind in kinds}
    old_tokens = {kind: uuid4().hex * 2 for kind in kinds}
    old_hashes = {kind: hashlib.sha256(token.encode()).hexdigest() for kind, token in old_tokens.items()}
    seed = await asyncpg.connect(dsn)
    monkeypatch.setenv("COPPA_BRAIN_RELAY_SECRET", RELAY)
    monkeypatch.setattr(student_auth, "enforce_rate_limit", AsyncMock())

    async def connect():
        return await asyncpg.connect(dsn)

    async def create(kind, *, role="STUDENT", verified=False, linked=False, recent=False, contact=True):
        await seed.execute(
            """INSERT INTO "User" (
                id, name, email, role, interests, "gradeLevel", "onboardingComplete",
                "coppaVerified", "parentId", "parentName", "parentEmail", "coppaPendingToken",
                "coppaTokenExpiresAt", username, "pinHash", "updatedAt"
            ) VALUES ($1, 'Fixture', $2, $3, ARRAY[]::text[], 'PLACEMENT', TRUE,
                $4, $5, $6, $7, $8, NOW() + CASE WHEN $9
                    THEN INTERVAL '72 hours' ELSE INTERVAL '1 hour' END,
                $10, $11, NOW())""",
            ids[kind], f"{ids[kind]}@example.invalid", role, verified,
            ids["parent"] if linked else None, "Recorded guardian" if contact else None,
            "recorded@example.invalid" if contact else None, old_hashes[kind], recent,
            names[kind], PIN_HASH,
        )

    async def snapshot(kind):
        return await seed.fetchrow(
            """SELECT "coppaPendingToken", "coppaTokenExpiresAt", "coppaVerified",
                       "parentId", "parentEmail", "parentName", "pinHash",
                       "gradeLevel", "onboardingComplete"
                 FROM "User" WHERE id = $1""", ids[kind],
        )

    # Both requests must read the same credential before either real UPDATE.
    # The database, not an in-memory mock, resolves the competing writes.
    barrier = asyncio.Barrier(2)

    class GatedConnection:
        def __init__(self, conn):
            self.conn = conn

        async def fetchrow(self, query, *args):
            row = await self.conn.fetchrow(query, *args)
            if query.startswith("SELECT id,"):
                await barrier.wait()
            return row

        async def close(self):
            await self.conn.close()

    async def gated_connect():
        return GatedConnection(await connect())

    test_app = FastAPI()
    test_app.include_router(student_auth.router)
    test_app.state.limiter = student_auth.limiter

    async def send(client, kind, token):
        result = await client.post("/auth/student/resend-consent", headers=HEADERS, json={
            "username": names[kind], "pin": "1234", "parent_verification_token": token,
        })
        assert result.status_code == 200, result.text
        return result.json()

    try:
        await create("parent", role="PARENT", verified=True)
        await create("pending")
        await create("verified", verified=True)
        await create("linked", linked=True)
        await create("recent", recent=True)
        await create("no_contact", contact=False)
        snapshots = {kind: await snapshot(kind) for kind in kinds}
        monkeypatch.setattr(student_auth, "get_db_conn", gated_connect)
        token_attempts = [uuid4().hex * 2 for _ in range(2)]
        async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as http:
            outcomes = await asyncio.wait_for(
                asyncio.gather(*(send(http, "pending", token) for token in token_attempts)),
                timeout=20,
            )
            winners = [i for i, outcome in enumerate(outcomes) if outcome["delivery"] is not None]
            assert len(winners) == 1
            assert outcomes[winners[0]]["delivery"] == {
                "parent_email": "recorded@example.invalid", "parent_name": "Recorded guardian",
                "student_name": "Fixture",
            }
            current = await snapshot("pending")
            assert current["coppaPendingToken"] == hashlib.sha256(token_attempts[winners[0]].encode()).hexdigest()
            assert current["coppaPendingToken"] != old_hashes["pending"]
            assert current["coppaTokenExpiresAt"] > snapshots["pending"]["coppaTokenExpiresAt"]
            for key in ("coppaVerified", "parentId", "parentEmail", "parentName", "pinHash",
                        "gradeLevel", "onboardingComplete"):
                assert current[key] == snapshots["pending"][key]

            # The next immediate request and non-pending rows cannot rotate.
            monkeypatch.setattr(student_auth, "get_db_conn", connect)
            assert await send(http, "pending", "f" * 64) == {"delivery": None}
            assert await snapshot("pending") == current
            for kind in kinds[1:]:
                assert await send(http, kind, "f" * 64) == {"delivery": None}
                assert await snapshot(kind) == snapshots[kind]

            # The actual verification handler rejects the former link even
            # with affirmative consent; the new link is not implicitly approved.
            monkeypatch.setattr(coppa, "_get_conn", connect)
            with pytest.raises(HTTPException) as stale:
                await coppa.verify_token(coppa.VerifyRequest(
                    token=old_tokens["pending"], consent=True, privacyNoticeVersion="2026-08-23",
                ))
            assert stale.value.status_code == 404
            with pytest.raises(HTTPException) as missing_consent:
                await coppa.verify_token(coppa.VerifyRequest(
                    token=token_attempts[winners[0]], consent=False, privacyNoticeVersion="2026-08-23",
                ))
            assert missing_consent.value.status_code == 422
            assert await snapshot("pending") == current
    finally:
        try:
            await seed.execute('DELETE FROM "User" WHERE id = ANY($1::text[])', [
                ids[kind] for kind in kinds if kind != "parent"
            ])
            await seed.execute('DELETE FROM "User" WHERE id = $1', ids["parent"])
        finally:
            await seed.close()
