"""Unauthenticated admin and experiments routes must not serve."""
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.student_auth import mint_student_token
from app.main import app

client = TestClient(app)


@pytest.fixture
def stored_student(monkeypatch):
    """Mock the durable identity lookup; mounted family tests use real PostgreSQL."""
    from app import config

    conn = AsyncMock()
    conn.fetchrow.return_value = {"role": "STUDENT", "coppaVerified": True}
    conn.fetchval.return_value = "STUDENT"
    monkeypatch.setattr(config, "get_db_conn", AsyncMock(return_value=conn))
    return conn


def _student_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {mint_student_token('student-123')}"}


def test_admin_env_check_requires_auth():
    response = client.get("/admin/env-check")
    assert response.status_code == 401
    assert "users_total" not in response.text


def test_admin_env_check_brain_prefix_requires_auth():
    response = client.get("/brain/admin/env-check")
    assert response.status_code == 401
    assert "users_total" not in response.text


def test_admin_seed_requires_auth():
    response = client.post("/admin/seed")
    assert response.status_code == 401


def test_student_cannot_read_admin_env_check(stored_student):
    response = client.get("/admin/env-check", headers=_student_headers())
    assert response.status_code == 403
    assert "users_total" not in response.text
    stored_student.fetchval.assert_awaited_once_with('SELECT role FROM "User" WHERE id = $1', "student-123")
    stored_student.fetchrow.assert_awaited_once_with('SELECT role, "coppaVerified" FROM "User" WHERE id = $1', "student-123")
    assert stored_student.close.await_count == 2


def test_experiments_list_requires_auth():
    response = client.get("/experiments")
    assert response.status_code == 401


def test_experiments_detail_requires_auth():
    response = client.get("/experiments/exp-elephant-toothpaste")
    assert response.status_code == 401


def test_experiments_start_requires_auth():
    response = client.post("/experiments/exp-elephant-toothpaste/start")
    assert response.status_code == 401


def test_experiments_brain_prefix_requires_auth():
    response = client.get("/brain/experiments")
    assert response.status_code == 401


def test_signed_in_student_can_list_experiments(stored_student):
    response = client.get("/experiments", headers=_student_headers())
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert any(item.get("id") == "exp-elephant-toothpaste" for item in body)
    assert any(item.get("id") == "exp-yeast-balloon" for item in body)
    stored_student.fetchval.assert_awaited_once_with('SELECT role FROM "User" WHERE id = $1', "student-123")
    stored_student.fetchrow.assert_awaited_once_with('SELECT role, "coppaVerified" FROM "User" WHERE id = $1', "student-123")
    assert stored_student.close.await_count == 2


def test_experiments_seal_requires_auth():
    response = client.post(
        "/experiments/exp-yeast-balloon/seal",
        json={"student_id": "student-123", "reflection": "The balloon stood up because yeast made CO2."},
    )
    assert response.status_code == 401

