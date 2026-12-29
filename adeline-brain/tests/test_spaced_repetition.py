"""Exercise SM-2 through mounted authorized routes and real migrated PostgreSQL."""
from datetime import datetime, timedelta, timezone

import pytest
from tests.fixtures_quality_accounts import quality_accounts as _quality_accounts  # noqa: F401
from tests.fixtures_quality_accounts import headers_for, requires_db

pytestmark = [requires_db, pytest.mark.asyncio]


async def test_due_reviews_and_self_rating_are_private_and_durable(quality_accounts):
    a = quality_accounts
    url = "/learning/reviews"
    h = headers_for(a.learner)
    parent = headers_for(a.parent)
    sibling = headers_for(a.sibling)
    own = f"{url}/{a.learner}"
    assert (await a.client.get(own)).status_code == 401
    r = await a.client.get(own, headers=h)
    assert r.status_code == 200 and r.json() == {"reviews": [], "total": 0}, r.text
    assert (await a.client.get(own, headers=sibling)).status_code == 403
    body = {"concept_id": "fixture-photosynthesis", "track": "CREATION_SCIENCE", "quality": 5}
    assert (await a.client.post(url, json=body)).status_code == 401
    assert (await a.client.post(url, headers=parent, json=body)).status_code == 403
    assert (await a.client.post(url, headers=h, json={**body, "student_id": a.sibling})).status_code == 403
    assert (await a.client.post(url, headers=h, json={**body, "quality": 6})).status_code == 422
    assert (await a.client.post(url, headers=h, json={**body, "track": "UNKNOWN"})).status_code == 422
    for expected_reps, expected_interval in [(1, 1), (2, 6), (3, 16)]:
        r = await a.client.post(url, headers=h, json=body)
        assert r.status_code == 200, r.text
        result = r.json()
        assert result["repetitions"] == expected_reps and result["new_interval"] == expected_interval
    row = await a.conn.fetchrow(
        'SELECT "studentId", interval, repetitions, "dueAt" FROM "SpacedRepetitionCard" WHERE "studentId" = $1',
        a.learner,
    )
    assert row["studentId"] == a.learner and row["interval"] == 16 and row["repetitions"] == 3
    assert row["dueAt"] > datetime.now(timezone.utc).replace(tzinfo=None)
    assert await a.conn.fetchval('SELECT count(*) FROM "SpacedRepetitionCard" WHERE "studentId" = $1', a.sibling) == 0
    yesterday = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
    await a.conn.execute('UPDATE "SpacedRepetitionCard" SET "dueAt" = $1 WHERE "studentId" = $2', yesterday, a.learner)
    for auth in (h, parent):
        r = await a.client.get(own, headers=auth)
        assert r.status_code == 200 and r.json()["total"] == 1, r.text
        assert r.json()["reviews"][0]["concept_id"] == body["concept_id"]
    r = await a.client.post(url, headers=h, json={**body, "quality": 0})
    assert r.status_code == 200 and r.json()["repetitions"] == 0 and r.json()["new_interval"] == 1, r.text
    assert (await a.client.get(own, headers=h)).json()["total"] == 0
    # A self-rating changes only the review schedule, not demonstrated mastery or transcript.
    assert await a.conn.fetchval('SELECT count(*) FROM "StandardMastery" WHERE "studentId" = $1', a.learner) == 0
    assert await a.conn.fetchval('SELECT count(*) FROM "TranscriptEntry" WHERE "studentId" = $1', a.learner) == 0
