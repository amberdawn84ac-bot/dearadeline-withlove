"""Direct Brain auth must not give an unapproved account learner access."""
import json
import os
import time
from urllib.parse import urlparse
from uuid import uuid4
from unittest.mock import AsyncMock, Mock

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from jwt.exceptions import PyJWKClientConnectionError

from app.api import consent_boundary, middleware, realtime


def bearer(user="learner", **claims):
    return jwt.encode(
        {"sub": user, "aud": "authenticated", "exp": time.time() + 300, **claims},
        middleware.STUDENT_JWT_SECRET, algorithm="HS256",
    )


def auth(user="learner", **claims):
    return {"Authorization": f"Bearer {bearer(user, **claims)}"}


@pytest.fixture
def boundary_app():
    app = FastAPI()
    app.add_middleware(consent_boundary.ConsentBoundaryMiddleware)

    @app.api_route("/{path:path}", methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"])
    def reached(path: str):
        # Represents a mounted API handler; if this is reached the boundary
        # allowed processing. Real mounted-route coverage below verifies wiring.
        return {"reached": path}

    return TestClient(app)


@pytest.fixture
def pending(monkeypatch):
    lookup = AsyncMock(return_value={"role": "STUDENT", "coppaVerified": False})
    monkeypatch.setattr(consent_boundary, "_account_state", lookup)
    return lookup


@pytest.mark.parametrize("path", [
    "/experiments", "/brain/experiments", "/students/learner/profile",
    "/brain/conversation/stream", "/brain/api/onboarding/imposter",
    "/monitor/learner/ticket", "/brain/auth/dashboard", "/brain/auth/parent/bootstrap",
])
def test_pending_bearer_claim_cannot_bypass_enrollment(boundary_app, pending, path):
    # Authenticated but misleading role/grade/consent claims have no authority.
    response = boundary_app.post(path, headers=auth(app_metadata={"role": "PARENT"}, coppaVerified=True, grade="12"))
    assert response.status_code == 403
    assert "guardian" in response.json()["detail"]
    assert response.headers["Cache-Control"] == "private, no-store"
    pending.assert_awaited_once_with("learner")


def test_pending_cookie_cannot_bypass_enrollment(boundary_app, pending):
    response = boundary_app.get("/brain/experiments", headers={"Cookie": f"auth_token={bearer()}"})
    assert response.status_code == 403
    pending.assert_awaited_once_with("learner")


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/onboarding/"), ("POST", "/brain/api/onboarding"),
    ("PATCH", "/brain/api/onboarding"), ("POST", "/api/coppa/token"),
    ("POST", "/brain/api/coppa/verify"), ("POST", "/brain/auth/student/resend-consent"),
    ("POST", "/auth/student/login"), ("POST", "/auth/student/register"),
    ("GET", "/brain/auth/session"), ("DELETE", "/auth/session"),
    ("GET", "/health"), ("GET", "/brain/daily-bread"), ("OPTIONS", "/brain/experiments"),
])
def test_exact_consent_and_account_flow_exceptions(boundary_app, pending, method, path):
    response = boundary_app.request(method, path, headers=auth())
    assert response.status_code == 200
    pending.assert_not_awaited()


@pytest.mark.parametrize("state", [
    {"role": "STUDENT", "coppaVerified": True},
    {"role": "PARENT", "coppaVerified": False},
    {"role": "ADMIN", "coppaVerified": False},
])
def test_enrolled_verified_learner_and_household_roles_continue(boundary_app, monkeypatch, state):
    monkeypatch.setattr(consent_boundary, "_account_state", AsyncMock(return_value=state))
    assert boundary_app.get("/brain/experiments", headers=auth()).status_code == 200


def test_missing_user_blocked_except_initial_bootstrap(boundary_app, monkeypatch):
    monkeypatch.setattr(consent_boundary, "_account_state", AsyncMock(return_value=None))
    assert boundary_app.get("/brain/experiments", headers=auth()).status_code == 403
    assert boundary_app.post("/brain/auth/parent/bootstrap", headers=auth()).status_code == 200
    assert boundary_app.get("/brain/auth/parent/bootstrap", headers=auth()).status_code == 403


def test_consent_db_outage_fails_closed(boundary_app, monkeypatch):
    monkeypatch.setattr(consent_boundary, "_account_state", AsyncMock(side_effect=RuntimeError("synthetic DB outage")))
    response = boundary_app.get("/brain/experiments", headers=auth())
    assert response.status_code == 503
    assert "synthetic DB outage" not in response.text


def test_unknown_or_unavailable_signing_key_fails_closed(boundary_app, pending, monkeypatch):
    assert boundary_app.get("/brain/experiments", headers={"Authorization": "Bearer forged"}).status_code == 401
    fake = Mock()
    fake.get_signing_key_from_jwt.side_effect = PyJWKClientConnectionError("synthetic JWKS outage")
    monkeypatch.setattr(middleware, "_get_jwks_client", lambda: fake)
    token = jwt.encode({"sub": "learner", "aud": "authenticated"}, "synthetic-test-key",
                       algorithm="HS256", headers={"kid": "unit"})
    assert boundary_app.get("/brain/experiments", headers={"Authorization": f"Bearer {token}"}).status_code == 503
    pending.assert_not_awaited()


def test_machine_internal_key_request_uses_existing_route_auth(boundary_app, pending):
    assert boundary_app.get("/health/detailed", headers={"X-Internal-Key": "synthetic"}).status_code == 200
    pending.assert_not_awaited()


@pytest.mark.asyncio
async def test_monitor_ticket_rechecks_pending_state(monkeypatch):
    monkeypatch.setattr(realtime, "_account_state", AsyncMock(return_value={"role": "STUDENT", "coppaVerified": False}))
    next_check = AsyncMock(return_value="learner")
    monkeypatch.setattr(realtime, "verify_student_access_for_user", next_check)
    ws = Mock()
    ws.headers = {"sec-websocket-protocol": "adeline-monitor, " + "A" * 43}
    monkeypatch.setattr(realtime.redis_client, "getdel", AsyncMock(return_value='{"caller":"learner","student":"learner"}'))
    assert await realtime._authorize_monitor(ws, "learner") is None
    next_check.assert_not_awaited()


def test_daily_bread_deep_dive_requires_enrollment_and_shared_verse_stays_public(monkeypatch):
    from app.api import daily_bread
    from app.connections import redis_client as redis_module
    from app.main import app
    from app.services import sefaria

    lookup = AsyncMock(return_value={"role": "STUDENT", "coppaVerified": False})
    monkeypatch.setattr(consent_boundary, "_account_state", lookup)
    fetch = AsyncMock(return_value=None)
    synthesis = AsyncMock(return_value=(None, []))
    monkeypatch.setattr(sefaria, "fetch_biblical_text", fetch)
    monkeypatch.setattr(daily_bread, "_build_deep_dive_study", synthesis)
    cache = AsyncMock()
    cache.get.return_value = json.dumps(daily_bread._complete_lesson(dict(daily_bread._FALLBACKS[0])))
    monkeypatch.setattr(redis_module, "redis_client", cache)
    client = TestClient(app)

    for route in ("/daily-bread/deep-dive", "/brain/daily-bread/deep-dive"):
        denied = client.post(route, json={"reference": "Proverbs 3:5-6"})
        assert denied.status_code == 401, denied.text
        denied = client.post(route, json={"reference": "Proverbs 3:5-6"}, headers=auth())
        assert denied.status_code == 403, denied.text
    fetch.assert_not_awaited()
    synthesis.assert_not_awaited()

    lookup.return_value = {"role": "STUDENT", "coppaVerified": True}
    accepted = client.post("/brain/daily-bread/deep-dive", json={"reference": "Proverbs 3:5-6"}, headers=auth())
    assert accepted.status_code == 200, accepted.text
    fetch.assert_awaited_once_with("Proverbs 3:5-6")
    synthesis.assert_awaited_once()
    # The shared, date-keyed devotional is not personalized and remains public.
    daily = client.get("/brain/daily-bread")
    assert daily.status_code == 200 and daily.json()["reference"] == daily_bread._FALLBACKS[0]["reference"]
    lookup.return_value = {"role": "STUDENT", "coppaVerified": False}
    public_with_pending_cookie = client.get("/brain/daily-bread", headers={"Cookie": f"auth_token={bearer()}"})
    assert public_with_pending_cookie.status_code == 200
    assert cache.get.await_count == 2


@pytest.mark.asyncio
async def test_mounted_brain_boundary_with_disposable_postgres(monkeypatch):
    """Uses real JWT verification, mounted handler, and durable account rows."""
    from app import config
    from app.main import app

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

    ids = {kind: str(uuid4()) for kind in ("pending", "approved", "parent-new", "unknown", "outsider", "admin")}
    seed = await asyncpg.connect(dsn)

    async def connect():
        return await asyncpg.connect(dsn)

    monkeypatch.setattr(config, "get_db_conn", connect)
    try:
        for kind, verified in (("pending", False), ("approved", True)):
            uid = ids[kind]
            await seed.execute(
                """INSERT INTO "User" (id,name,email,role,interests,"gradeLevel","coppaVerified","updatedAt")
                   VALUES ($1,'Synthetic learner',$2,'STUDENT',ARRAY[]::text[],'12',$3,NOW())""",
                uid, f"{uid}@example.invalid", verified,
            )
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for path in ("/experiments", "/brain/experiments"):
                pending_response = await client.get(path, headers=auth(ids["pending"]))
                assert pending_response.status_code == 403
                approved = await client.get(path, headers=auth(ids["approved"]))
                assert approved.status_code == 200, approved.text
            unknown = await client.get("/brain/experiments", headers=auth(ids["unknown"]))
            assert unknown.status_code == 403
            read = await client.get("/brain/api/onboarding", headers=auth(ids["pending"]))
            assert read.is_success and read.json()["user"]["requiresCoppaVerification"] is True
            attempt = await client.post("/brain/auth/parent/bootstrap",
                                        headers=auth(ids["pending"], email="bad@example.invalid"),
                                        json={"name": "Cannot become a parent"})
            assert attempt.status_code == 403
            assert await seed.fetchval('SELECT role FROM "User" WHERE id=$1', ids["pending"]) == "STUDENT"
            uid = ids["parent-new"]
            bootstrap = await client.post("/brain/auth/parent/bootstrap",
                                          headers=auth(uid, email=f"{uid}@example.invalid"),
                                          json={"name": "Synthetic guardian"})
            assert bootstrap.is_success, bootstrap.text
            dashboard = await client.get("/brain/auth/dashboard", headers=auth(uid))
            assert dashboard.is_success and dashboard.json()["role"] == "PARENT"
            # Link the two synthetic learners to this parent without altering
            # consent. Guardian management remains available; academic access
            # must distinguish an approved learner from a pending one.
            await seed.execute('UPDATE "User" SET "parentId"=$1 WHERE id=ANY($2::text[])',
                               uid, [ids["pending"], ids["approved"]])
            approved = await client.get(f'/brain/classroom/{ids["approved"]}', headers=auth(uid))
            assert approved.status_code == 200, approved.text
            pending = await client.get(f'/brain/classroom/{ids["pending"]}', headers=auth(uid))
            assert pending.status_code == 403, pending.text
            profile = await client.get(f'/brain/students/{ids["pending"]}/profile', headers=auth(uid))
            assert profile.status_code == 200, profile.text
            profile = await client.patch(f'/brain/students/{ids["pending"]}/profile',
                                         headers=auth(uid), json={"display_name": "Synthetic pending renamed"})
            assert profile.status_code == 200, profile.text
            assert await seed.fetchval('SELECT "coppaVerified" FROM "User" WHERE id=$1', ids["pending"]) is False
            # A parent cannot access another family's learner even with a
            # misleading JWT role claim; admin oversight follows the stored role.
            for kind, role in (("outsider", "PARENT"), ("admin", "ADMIN")):
                account_id = ids[kind]
                await seed.execute('''INSERT INTO "User" (id,name,email,role,interests,"updatedAt")
                                      VALUES ($1,'Synthetic account',$2,$3,ARRAY[]::text[],NOW())''',
                                   account_id, f"{account_id}@example.invalid", role)
            stranger = await client.get(f'/brain/students/{ids["pending"]}/profile',
                                        headers=auth(ids["outsider"], app_metadata={"role": "ADMIN"}))
            assert stranger.status_code == 403
            admin = await client.get(f'/brain/classroom/{ids["pending"]}', headers=auth(ids["admin"]))
            assert admin.status_code == 200, admin.text
    finally:
        try:
            await seed.execute('DELETE FROM "User" WHERE id = ANY($1::text[])', list(ids.values()))
        finally:
            await seed.close()
