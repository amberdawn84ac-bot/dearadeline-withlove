from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import classrooms


@pytest.mark.asyncio
async def test_saved_work_stays_scoped_to_requested_learner(monkeypatch):
    db = AsyncMock()
    db.fetch.return_value = [
        {
            "id": "attempt",
            "content": '{"text":"I drew two layers.","scene_id":"predict"}',
            "createdAt": datetime(2026, 8, 12, tzinfo=timezone.utc),
            "planItemId": f"{classrooms.CLASSROOM_VERSION}:river",
            "title": "River lab",
            "status": "reviewed",
            "review": {"message": "Reviewed.", "findings": [{"next_step": "Try another pour."}]},
        }
    ]
    monkeypatch.setattr(classrooms, "get_db_conn", AsyncMock(return_value=db))

    result = await classrooms.list_saved_classroom_work("learner-one", _user="parent")
    sql, learner, revision = db.fetch.call_args.args
    assert learner == "learner-one"
    assert revision == classrooms.CLASSROOM_VERSION
    assert 'WHERE e."studentId"=$1' in sql
    assert 'x."studentId"=e."studentId"' in sql
    assert 'a."studentId"=e."studentId"' in sql
    assert result[0]["item_id"] == "river"
    assert result[0]["scene_id"] == "predict"
    assert result[0]["review_status"] == "reviewed"
    assert result[0]["next_steps"] == ["Try another pour."]
    assert "credit" not in result[0]
    db.close.assert_awaited_once()


def test_saved_work_route_requires_authentication(monkeypatch):
    connect = AsyncMock()
    monkeypatch.setattr(classrooms, "get_db_conn", connect)
    app = FastAPI()
    app.include_router(classrooms.router)

    with TestClient(app) as client:
        response = client.get("/classroom/learner-one/records/saved-work")
    assert response.status_code in {401, 403}
    connect.assert_not_awaited()
