"""GenUI authorization and persistence against a disposable PostgreSQL database."""
import json
import os
from urllib.parse import urlparse
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app import config
from app.main import app
from app.api.student_auth import mint_student_token
from app.models.student import StudentState


@pytest_asyncio.fixture
async def household(monkeypatch):
    url = urlparse(config.POSTGRES_DSN)
    safe = (config.ADELINE_ENV == "test" and url.hostname in {"localhost", "127.0.0.1", "::1"}
            and url.path in {"/adeline_test", "/adeline_ci"})
    if not safe:
        if os.getenv("CI"):
            pytest.fail("GenUI integration requires the disposable CI database")
        pytest.skip("Requires a disposable local PostgreSQL database")
    # A pool is event-loop-owned. Never use a previous test's closed loop.
    monkeypatch.setattr(config, "_db_pool", None)
    monkeypatch.setattr(config, "_db_pool_lock", None)
    marker = uuid4().hex
    ids = {role: f"genui-{role}-{marker}" for role in ("parent", "learner", "outsider")}
    conn = await config.get_db_conn()
    try:
        for role, parent in [("parent", None), ("learner", ids["parent"]), ("outsider", None)]:
            user = ids[role]
            await conn.execute(
                'INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                user, f"{user}@example.test", "PARENT" if role == "parent" else "STUDENT", parent,
            )
    finally:
        await conn.close()
    try:
        yield ids
    finally:
        conn = await config.get_db_conn()
        try:
            all_ids = list(ids.values())
            for table in ("LearningRecord", "ComponentInteractionLog", "SpacedRepetitionCard",
                          "TranscriptEntry"):
                await conn.execute(f'DELETE FROM "{table}" WHERE "studentId"=ANY($1::text[])', all_ids)
            await conn.execute('DELETE FROM "User" WHERE id=ANY($1::text[])', all_ids)
        finally:
            await conn.close()
            await config.close_db_pool()


def auth(user):
    return {"Authorization": f"Bearer {mint_student_token(user)}"}


def callback(student, event, state=None):
    return {
        "student_id": student, "lesson_id": "lesson-abc",
        "component_type": "AdaptiveQuiz", "event": event,
        "state": state or {}, "track": "TRUTH_HISTORY",
    }


async def records(learner):
    conn = await config.get_db_conn()
    try:
        rows = await conn.fetch(
            'SELECT verb, completion, "scoreRaw", "statementJson", timestamp FROM "LearningRecord" WHERE "studentId"=$1',
            learner,
        )
        assert await conn.fetchval('SELECT count(*) FROM "SpacedRepetitionCard" WHERE "studentId"=$1', learner) == 0
        assert await conn.fetchval('SELECT count(*) FROM "TranscriptEntry" WHERE "studentId"=$1', learner) == 0
        return rows
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_on_answer_is_formative_not_mastery(household):
    learner = household["learner"]
    body = callback(learner, "onAnswer", {"isCorrect": True})
    body["concept_id"] = "client-asserted-concept"
    with patch("app.api.genui.load_student_state", new_callable=AsyncMock,
               return_value=StudentState(student_id=learner)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/genui/callback", json=body, headers=auth(learner))
    assert resp.status_code == 200, resp.text
    assert resp.json()["success"]
    assert 0.0 <= resp.json()["updated_mastery"] <= 1.0
    rows = await records(learner)
    assert len(rows) == 1
    assert rows[0]["verb"] == "interacted"
    assert rows[0]["scoreRaw"] is None and not rows[0]["completion"]
    assert json.loads(rows[0]["statementJson"])["context"]["extensions"]["https://adeline.app/evidence/formative-only"]
    assert rows[0]["timestamp"] is not None


@pytest.mark.asyncio
async def test_on_complete_persists_completion_without_credit(household):
    learner = household["learner"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/genui/callback", json=callback(learner, "onComplete"), headers=auth(learner))
    assert resp.status_code == 200, resp.text
    rows = await records(learner)
    assert len(rows) == 1 and rows[0]["verb"] == "completed"
    assert rows[0]["completion"] and rows[0]["scoreRaw"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("event,state", [("onHint", {"hintsUsed": 3}), ("onStruggle", {"wrongAttempts": 2})])
async def test_scaffold_feedback(household, event, state):
    learner = household["learner"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/genui/callback", json=callback(learner, event, state), headers=auth(learner))
    assert resp.status_code == 200, resp.text
    assert resp.json()["success"] and resp.json()["should_re_render"]
    if event == "onStruggle":
        assert resp.json()["new_state"]["scaffolding_level"] == 1
    assert not await records(learner)


@pytest.mark.asyncio
async def test_unrelated_identity_cannot_submit_or_request_remediation(household):
    learner = household["learner"]
    rem = {
        "student_id": learner, "lesson_id": "lesson-abc", "source_component_id": "fixture",
        "component_type": "AdaptiveQuiz", "event": "onStruggle",
        "student_state": {"wrongAttempts": 2}, "track": "TRUTH_HISTORY",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for path, body in [
            ("/genui/callback", callback(learner, "onComplete")),
            ("/genui/telemetry", callback(learner, "completion")),
            ("/genui/remediate", rem),
        ]:
            response = await client.post(path, json=body, headers=auth(household["outsider"]))
            assert response.status_code == 403, response.text
            response = await client.post(path, json=body)
            assert response.status_code == 401, response.text
        # A genuine parent may preview remediation, but may not author a
        # child's academic interaction or completion event.
        for path in ("/genui/callback", "/genui/telemetry"):
            response = await client.post(path, json=callback(learner, "onComplete"), headers=auth(household["parent"]))
            assert response.status_code == 403, response.text
        response = await client.post("/genui/remediate", json=rem, headers=auth(household["parent"]))
        assert response.status_code == 200 and "TaskScaffold" in response.text
    assert not await records(learner)
    conn = await config.get_db_conn()
    try:
        assert await conn.fetchval('SELECT count(*) FROM "ComponentInteractionLog" WHERE "studentId"=$1', learner) == 0
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_authorized_telemetry_is_persisted_without_raw_student_text(household):
    learner = household["learner"]
    with patch("app.api.genui.load_student_state", new_callable=AsyncMock,
               return_value=StudentState(student_id=learner)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for event, state in [
                ("struggle", {"wrongAttempts": 2, "privateText": "not stored"}),
                ("completion", {"privateText": "not stored"}),
            ]:
                resp = await client.post("/genui/telemetry", json=callback(learner, event, state), headers=auth(learner))
                assert resp.status_code == 202, resp.text
    conn = await config.get_db_conn()
    try:
        telemetry = await conn.fetch(
            'SELECT "interactionType", "struggleCount", context FROM "ComponentInteractionLog" WHERE "studentId"=$1',
            learner,
        )
        assert {x["interactionType"] for x in telemetry} == {"struggled", "completed"}
        assert all("privateText" not in x["context"] for x in telemetry)
        assert next(x["struggleCount"] for x in telemetry if x["interactionType"] == "struggled") == 2
    finally:
        await conn.close()
    rows = await records(learner)
    assert {r["verb"] for r in rows} == {"interacted", "completed"}
    assert all(r["scoreRaw"] is None for r in rows)


@pytest.mark.asyncio
async def test_widget_persistence_failure_is_not_reported_as_success(household):
    learner = household["learner"]
    with patch("app.api.learning_records.record_learning", new_callable=AsyncMock,
               return_value=type("Result", (), {"recorded": 0})()):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/genui/callback", json=callback(learner, "onComplete"), headers=auth(learner))
    assert resp.status_code == 503
    assert not await records(learner)

