"""Synthetic accounts in the disposable CI database; never production."""
from types import SimpleNamespace
from urllib.parse import urlparse
from uuid import uuid4
import os
import time

import jwt
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app import config
from app.main import app

requires_db = pytest.mark.skipif(
    os.getenv("RUN_FAMILY_JOURNEY") != "1",
    reason="Requires disposable migrated PostgreSQL in CI",
)

def headers_for(user_id):
    token = jwt.encode(
        {"sub": user_id, "aud": "authenticated", "exp": time.time() + 300},
        config.STUDENT_JWT_SECRET, algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture(name="quality_accounts")
async def quality_accounts(monkeypatch):
    db = urlparse(config.POSTGRES_DSN)
    assert config.ADELINE_ENV == "test"
    assert db.hostname in {"localhost", "127.0.0.1", "::1"}
    assert db.path in {"/adeline_test", "/adeline_ci"}
    monkeypatch.setattr(config, "_db_pool", None)
    monkeypatch.setattr(config, "_db_pool_lock", None)
    suffix = uuid4().hex
    parent, learner, sibling = (f"quality-{role}-{suffix}" for role in ("parent", "student", "sibling"))
    ids = [parent, learner, sibling]
    conn = await config.get_db_conn()
    try:
        for uid, role, grade, owner in [
            (parent, "PARENT", None, None),
            (learner, "STUDENT", "8", parent),
            (sibling, "STUDENT", "6", parent),
        ]:
            await conn.execute(
                'INSERT INTO "User"(id,name,email,role,"gradeLevel","parentId","coppaVerified") VALUES ($1,$2,$3,$4,$5,$6,TRUE)',
                uid, uid, f"{uid}@example.test", role, grade, owner,
            )
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield SimpleNamespace(client=client, conn=conn, parent=parent, learner=learner, sibling=sibling)
    finally:
        await conn.execute('DELETE FROM student_journal WHERE student_id = ANY($1::text[])', ids)
        await conn.execute('DELETE FROM "SpacedRepetitionCard" WHERE "studentId" = ANY($1::text[])', ids)
        await conn.execute('DELETE FROM "User" WHERE id = ANY($1::text[])', ids)
        await conn.close()
        pool = config._db_pool
        if pool is not None:
            await pool.close()

