"""Only an existing parent may explicitly approve their own linked learner."""
import asyncio
import os
import secrets
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from app.main import app


PAYLOAD = {
    "guardian_confirmed": True, "privacy_consent": True,
    "privacy_notice_version": "2026-08-23",
}
PATH = "/api/parent/students/synthetic-child/consent"


@pytest.mark.parametrize("payload", [
    {"guardian_confirmed": False, **{k: v for k, v in PAYLOAD.items() if k != "guardian_confirmed"}},
    {**PAYLOAD, "privacy_consent": False},
    {**PAYLOAD, "guardian_confirmed": "true"},
    {**PAYLOAD, "privacy_consent": 1},
    {**PAYLOAD, "privacy_notice_version": "2026-01-01"},
    {"privacy_consent": True, "privacy_notice_version": "2026-08-23"},
])
def test_incomplete_or_invalid_acknowledgment_cannot_approve(payload):
    with patch("app.api.parent._get_conn") as factory:
        assert TestClient(app).post(PATH, json=payload).status_code == 422
    factory.assert_not_called()


@pytest.mark.parametrize("parent,learner,expected", [
    (None, None, 403),
    ({"role": "STUDENT", "email": "synthetic@example.invalid"}, None, 403),
    ({"role": "ADMIN", "email": "synthetic@example.invalid"}, None, 403),
    ({"role": "PARENT", "email": ""}, None, 403),
    ({"role": "PARENT", "email": "synthetic@example.invalid"}, None, 404),
    ({"role": "PARENT", "email": "synthetic@example.invalid"}, {"coppaVerified": True}, 200),
])
def test_ineligible_or_already_approved_accounts_are_not_mutated(parent, learner, expected):
    conn = AsyncMock()
    conn.transaction = MagicMock()
    conn.fetchrow.side_effect = [parent, learner]
    with (
        patch("app.api.parent.get_current_user_id", return_value="synthetic-parent"),
        patch("app.api.parent._get_conn") as factory,
        patch("app.services.rate_limit.enforce_rate_limit", new=AsyncMock()),
    ):
        factory.return_value.__aenter__.return_value = conn
        response = TestClient(app).post(PATH, json=PAYLOAD)
    assert response.status_code == expected
    conn.execute.assert_not_awaited()
    if learner:
        assert response.json() == {"ok": True, "approved": True}
    if parent and parent["role"] == "PARENT" and parent.get("email"):
        sql, student_id, parent_id = conn.fetchrow.await_args.args
        assert 'WHERE id = $1 AND "parentId" = $2 AND role = \'STUDENT\'' in sql
        assert "FOR UPDATE" in sql
        assert (student_id, parent_id) == ("synthetic-child", "synthetic-parent")


@pytest.mark.asyncio
async def test_disposable_postgres_same_owner_approval_is_atomic_and_idempotent(monkeypatch):
    """Exercise mounted routes, signed test identities and concurrent real row locks."""
    dsn = os.getenv("POSTGRES_DSN", "")
    parsed = urlparse(dsn)
    if not (
        os.getenv("ADELINE_ENV") == "test"
        and os.getenv("RUN_FAMILY_JOURNEY") == "1"
        and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        and parsed.path in {"/adeline_test", "/adeline_ci"}
    ):
        pytest.skip("Requires the local disposable CI PostgreSQL database")
    import asyncpg
    from app import config
    from app.api.student_auth import mint_student_token
    from app.services import rate_limit

    ids = {kind: str(uuid4()) for kind in ("parent", "outsider", "child", "unlinked", "approved")}
    seed = await asyncpg.connect(dsn)
    pending_token = secrets.token_hex(32)
    old_contact = "saved-contact@example.invalid"

    async def connect():
        return await asyncpg.connect(dsn)

    monkeypatch.setattr(config, "get_db_conn", connect)
    monkeypatch.setattr(rate_limit, "enforce_rate_limit", AsyncMock())

    def auth(kind):
        return {"Authorization": "Bearer " + mint_student_token(ids[kind])}

    try:
        for kind in ("parent", "outsider"):
            await seed.execute(
                '''INSERT INTO "User"(id,name,email,role,"coppaVerified","updatedAt")
                   VALUES ($1,'Synthetic guardian',$2,'PARENT',TRUE,NOW())''',
                ids[kind], ids[kind] + "@example.invalid",
            )
        for kind in ("child", "unlinked", "approved"):
            await seed.execute(
                '''INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified","gradeLevel",
                       "parentEmail","parentName","coppaPendingToken","coppaTokenExpiresAt","updatedAt")
                   VALUES ($1,'Synthetic learner',$2,'STUDENT',$3,$4,'6',$5,'Saved Guardian',
                       $6::text, CASE WHEN $6::text IS NULL THEN NULL ELSE NOW()+INTERVAL '1 hour' END,NOW())''',
                ids[kind], ids[kind] + "@example.invalid", None if kind == "unlinked" else ids["parent"],
                kind == "approved", old_contact, pending_token if kind == "child" else None,
            )
        await seed.execute(
            '''INSERT INTO student_profiles(id,name,grade_level,is_homestead)
               VALUES($1,'Existing saved profile','7',FALSE)''', ids["child"],
        )
        path = "/brain/api/parent/students/" + ids["child"] + "/consent"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post(path, json=PAYLOAD)).status_code == 401
            assert (await client.post(path, headers=auth("outsider"), json=PAYLOAD)).status_code == 404
            assert (await client.post(path, headers=auth("approved"), json=PAYLOAD)).status_code == 403
            assert (await client.post(path, headers=auth("parent"), json={**PAYLOAD, "privacy_consent": False})).status_code == 422
            assert (await client.post(path.replace(ids["child"], ids["unlinked"]), headers=auth("parent"), json=PAYLOAD)).status_code == 404
            before = await seed.fetchval('SELECT "coppaVerified" FROM "User" WHERE id=$1', ids["child"])
            assert before is False

            # Abort the audit write inside the transaction. Approval may not
            # persist independently from its consent record.
            class FailedAudit:
                def __init__(self, connection):
                    self.connection = connection

                def __getattr__(self, name):
                    return getattr(self.connection, name)

                async def execute(self, sql, *args):
                    if 'INSERT INTO "ChildPrivacyConsent"' in sql:
                        raise RuntimeError("synthetic audit failure")
                    return await self.connection.execute(sql, *args)

            async def fail_write():
                return FailedAudit(await asyncpg.connect(dsn))

            monkeypatch.setattr(config, "get_db_conn", fail_write)
            assert (await client.post(path, headers=auth("parent"), json=PAYLOAD)).status_code == 503
            assert not await seed.fetchval('SELECT "coppaVerified" FROM "User" WHERE id=$1', ids["child"])
            assert await seed.fetchval('SELECT "coppaPendingToken" FROM "User" WHERE id=$1', ids["child"]) == pending_token
            monkeypatch.setattr(config, "get_db_conn", connect)

            # Force overlap with two separately mounted requests.
            async with seed.transaction():
                await seed.fetchrow('SELECT id FROM "User" WHERE id=$1 FOR UPDATE', ids["child"])
                tasks = [asyncio.create_task(client.post(path, headers=auth("parent"), json=PAYLOAD)) for _ in range(2)]
                await asyncio.sleep(.1)
                assert not any(task.done() for task in tasks)
            results = await asyncio.wait_for(asyncio.gather(*tasks), timeout=15)
            assert all(result.status_code == 200 for result in results)
            assert all(result.json() == {"ok": True, "approved": True} for result in results)
            assert (await client.post(path, headers=auth("parent"), json=PAYLOAD)).status_code == 200
        record = await seed.fetchrow('''SELECT "coppaVerified","parentId","parentEmail","parentName",
            "coppaPendingToken","coppaTokenExpiresAt" FROM "User" WHERE id=$1''', ids["child"])
        assert record["coppaVerified"] and record["parentId"] == ids["parent"]
        assert record["parentEmail"] == old_contact and record["parentName"] == "Saved Guardian"
        assert record["coppaPendingToken"] is None and record["coppaTokenExpiresAt"] is None
        audits = await seed.fetch('''SELECT "parentId","parentEmail",method,"privacyNoticeVersion"
            FROM "ChildPrivacyConsent" WHERE "studentId"=$1''', ids["child"])
        assert len(audits) == 1
        assert dict(audits[0]) == {"parentId": ids["parent"], "parentEmail": ids["parent"] + "@example.invalid",
            "method": "authenticated_parent_reconsent", "privacyNoticeVersion": "2026-08-23"}
        assert await seed.fetchval("SELECT name FROM student_profiles WHERE id=$1", ids["child"]) == "Existing saved profile"
        assert await seed.fetchval("SELECT grade_level FROM student_profiles WHERE id=$1", ids["child"]) == "7"
        assert not await seed.fetchval('SELECT "coppaVerified" FROM "User" WHERE id=$1', ids["unlinked"])
    finally:
        try:
            await seed.execute('DELETE FROM "ChildPrivacyConsent" WHERE "studentId"=ANY($1::text[])', list(ids.values()))
            await seed.execute("DELETE FROM student_profiles WHERE id=ANY($1::text[])", list(ids.values()))
            await seed.execute('DELETE FROM "User" WHERE id=ANY($1::text[])', list(ids.values()))
        finally:
            await seed.close()
