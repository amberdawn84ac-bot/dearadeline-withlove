"""Mounted project lifecycle: identity, catalog, portfolio and no unearned credit."""
import json
import pytest

from app.connections.journal_store import journal_store
from tests.fixtures_quality_accounts import quality_accounts as _quality_accounts  # noqa: F401
from tests.fixtures_quality_accounts import headers_for, requires_db

pytestmark = [requires_db, pytest.mark.asyncio]


async def test_project_catalog_filters_are_nonvacuous(quality_accounts):
    a = quality_accounts
    assert (await a.client.get("/projects")).status_code == 401
    assert (await a.client.get("/projects", headers=headers_for(a.parent))).status_code == 403
    h = headers_for(a.learner)
    r = await a.client.get("/projects", headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == len(data["projects"]) > 0
    for param, expected in [("track", "CREATIVE_ECONOMY"), ("difficulty", 1)]:
        r = await a.client.get("/projects", params={param: expected}, headers=h)
        assert r.status_code == 200, r.text
        matches = r.json()["projects"]
        assert matches and all(item[param] == expected for item in matches)
    project_id = data["projects"][0]["id"]
    r = await a.client.get(f"/projects/{project_id}", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == project_id
    assert r.json()["steps"] and r.json()["materials"]
    assert (await a.client.get("/projects/does-not-exist", headers=h)).status_code == 404


async def test_project_submission_is_learner_owned_and_never_awards_credit(quality_accounts):
    a = quality_accounts
    await journal_store.connect(retries=1)
    project_id = "proj-beeswax-lip-balm"
    h = headers_for(a.learner)
    body = {"student_id": a.learner, "project_id": project_id,
            "reflection": "I measured ingredients, made a labeled trial, and compared the cost."}
    start, seal = (f"/projects/{project_id}/{action}" for action in ("start", "seal"))
    for path in (start, seal):
        assert (await a.client.post(path, json=body)).status_code == 401
        assert (await a.client.post(path, headers=headers_for(a.parent), json={**body, "student_id": a.parent})).status_code == 403
        assert (await a.client.post(path, headers=h, json={**body, "student_id": a.sibling})).status_code == 403
        assert (await a.client.post(path, headers=h, json={**body, "project_id": "other-project"})).status_code == 422
    assert (await a.client.post(seal, headers=h, json={**body, "reflection": " " * 40})).status_code == 422
    assert (await a.client.post(start, headers=h, json=body)).status_code == 200
    assert await a.conn.fetchval('SELECT count(*) FROM student_journal WHERE student_id = $1', a.learner) == 0
    for _ in range(2):
        r = await a.client.post(seal, headers=h, json=body)
        assert r.status_code == 200, r.text
        assert r.json()["credit_hours"] == 0
        assert r.json()["learning_status"] == "EVIDENCE_RECORDED"
    rows = await a.conn.fetch(
        'SELECT completed_blocks, sources_json, student_id FROM student_journal WHERE student_id = ANY($1::text[])',
        [a.learner, a.sibling, a.parent],
    )
    assert len(rows) == 1 and rows[0]["student_id"] == a.learner
    assert rows[0]["completed_blocks"] == 0
    assert json.loads(rows[0]["sources_json"])[0]["content"] == body["reflection"]
    assert await a.conn.fetchval('SELECT count(*) FROM "TranscriptEntry" WHERE "studentId" = $1', a.learner) == 0
    assert await a.conn.fetchval('SELECT count(*) FROM "StandardMastery" WHERE "studentId" = $1', a.learner) == 0
