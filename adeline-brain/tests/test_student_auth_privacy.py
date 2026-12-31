"""Age-aware learner-first registration and guardian approval."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)
RELAY_SECRET = "test-consent-relay-not-production-0001"


def test_registration_does_not_return_a_student_session_before_approval():
    conn = AsyncMock()
    conn.transaction = MagicMock()
    conn.fetchrow.return_value = {
        "profile": {
            "id": "student-1",
            "name": "Learner",
            "role": "STUDENT",
            "username": "learner_1",
            "gradeLevel": "6",
            "linkCode": "ABCDEF123456",
            "xp": 0,
            "adeCoins": 0,
            "reputation": 0,
            "coppaVerified": False,
        }
    }
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY_SECRET}),
        patch("app.api.student_auth.get_db_conn", new=AsyncMock(return_value=conn)),
        patch("app.api.student_auth.uuid.uuid4", return_value="student-1"),
    ):
        response = client.post("/auth/student/register", headers={"X-Adeline-Consent-Relay": RELAY_SECRET}, json={
            "display_name": "Learner",
            "username": "learner_1",
            "pin": "1234",
            "grade_level": "6",
            "age_band": "UNDER_13",
            "parent_name": "Guardian",
            "parent_email": "guardian@example.com",
            "parent_verification_token": "b" * 64,
        })

    assert response.status_code == 200
    body = response.json()
    assert body["requires_parent_verification"] is True
    assert body["token"] is None
    insert_call = conn.execute.await_args_list[0]
    assert insert_call.args[4] == "PLACEMENT"
    assert len(conn.execute.await_args_list) == 1


def test_under_13_direct_registration_cannot_reserve_a_caller_chosen_token():
    payload = {
        "display_name": "Learner",
        "username": "direct_learner",
        "pin": "1234",
        "grade_level": "6",
        "age_band": "UNDER_13",
        "parent_name": "Guardian",
        "parent_email": "guardian@example.com",
        "parent_verification_token": "b" * 64,
    }
    conn_factory = AsyncMock(side_effect=AssertionError("Untrusted issuance must not open DB"))
    with (
        patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": RELAY_SECRET}),
        patch("app.api.student_auth.get_db_conn", new=conn_factory),
    ):
        response = client.post("/auth/student/register", json=payload)
        assert response.status_code == 403
    conn_factory.assert_not_awaited()


@pytest.mark.parametrize(("configured", "provided", "status"), [
    (RELAY_SECRET, "wrong", 403),
    ("", RELAY_SECRET, 503),
    ("short", "short", 503),
])
def test_invalid_relay_credentials_fail_closed(configured, provided, status):
    from app.api.consent_relay import require_consent_relay

    with patch.dict("os.environ", {"COPPA_BRAIN_RELAY_SECRET": configured}):
        with pytest.raises(HTTPException) as result:
            require_consent_relay(provided)
    assert result.value.status_code == status


def test_learner_13_or_older_can_start_and_link_a_parent_later():
    conn = AsyncMock()
    conn.transaction = MagicMock()
    conn.fetchrow.return_value = {
        "profile": {
            "id": "student-older",
            "name": "Older Learner",
            "role": "STUDENT",
            "username": "older_learner",
            "gradeLevel": "9",
            "linkCode": "123456ABCDEF",
            "xp": 0,
            "adeCoins": 0,
            "reputation": 0,
            "coppaVerified": True,
        }
    }
    with (
        patch("app.api.student_auth.get_db_conn", new=AsyncMock(return_value=conn)),
        patch("app.api.student_auth.uuid.uuid4", return_value="student-older"),
        patch("app.api.student_auth.mint_student_token", return_value="student-session"),
    ):
        response = client.post("/auth/student/register", json={
            "display_name": "Older Learner",
            "username": "older_learner",
            "pin": "1234",
            "grade_level": "9",
            "age_band": "13_OR_OLDER",
        })

    assert response.status_code == 200
    body = response.json()
    assert body["requires_parent_verification"] is False
    assert body["token"] == "student-session"
    assert body["user"]["link_code"] == "123456ABCDEF"
    insert_call = conn.execute.await_args_list[0]
    assert insert_call.args[4] == "9"
    assert insert_call.args[8] is None
    assert insert_call.args[9] is None
    assert insert_call.args[10] is True
    assert insert_call.args[11] is None
    assert insert_call.args[12] is None


def test_under_13_registration_requires_parent_contact():
    response = client.post("/auth/student/register", json={
        "display_name": "Learner",
        "username": "learner_2",
        "pin": "1234",
        "grade_level": "PLACEMENT",
        "age_band": "UNDER_13",
    })

    assert response.status_code == 422
    assert "parent or guardian" in str(response.json()).lower()


@pytest.mark.parametrize("parent_id", [None, "parent-1"])
def test_unverified_learner_cannot_log_in_even_with_parent_link(parent_id):
    import bcrypt

    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": "student-1",
        "pinHash": bcrypt.hashpw(b"1234", bcrypt.gensalt(rounds=4)).decode(),
        "parentId": parent_id,
        "coppaVerified": False,
    }
    with (
        patch("app.api.student_auth.get_db_conn", new=AsyncMock(return_value=conn)),
        patch("app.api.student_auth.load_student_user", new=AsyncMock()) as load_user,
        patch("app.api.student_auth.mint_student_token") as mint,
    ):
        response = client.post("/auth/student/login", json={"username": "learner_1", "pin": "1234"})

    assert response.status_code == 403
    assert "parent or guardian" in response.json()["detail"].lower()
    load_user.assert_not_awaited()
    mint.assert_not_called()


@pytest.mark.parametrize("parent_id", [None, "parent-1"])
def test_verified_linked_and_unlinked_learner_can_still_log_in(parent_id):
    import bcrypt

    from app.api.student_auth import StudentUserOut

    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": "student-1",
        "pinHash": bcrypt.hashpw(b"1234", bcrypt.gensalt(rounds=4)).decode(),
        "parentId": parent_id,
        "coppaVerified": True,
    }
    user = StudentUserOut(
        id="student-1", display_name="Learner", username="learner_1", xp=0,
        ade_coins=0, avatar_data={}, grade_level="6", link_code="ABCDEF123456",
        parent_id=parent_id, parent_display_name="Guardian" if parent_id else None,
        town_id=None, reputation=0,
    )
    with (
        patch("app.api.student_auth.get_db_conn", new=AsyncMock(return_value=conn)),
        patch("app.api.student_auth.load_student_user", new=AsyncMock(return_value=user)),
        patch("app.api.student_auth.mint_student_token", return_value="student-session") as mint,
    ):
        response = client.post("/auth/student/login", json={"username": "learner_1", "pin": "1234"})

    assert response.status_code == 200
    assert response.json()["token"] == "student-session"
    assert response.json()["user"]["parent_id"] == parent_id
    mint.assert_called_once_with("student-1")

