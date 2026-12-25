"""Session verification must never turn a rejected token into an authenticated cookie."""
import jwt
import pytest
from unittest.mock import Mock

from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError

from app.api import middleware
from app.api.student_auth import mint_student_token
from app.main import app


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("error,status", [
    (PyJWKClientConnectionError("unreachable"), 503),
    (PyJWKClientError("unknown signing key"), 401),
])
def test_signing_key_outage_is_distinct_from_a_rejected_token(monkeypatch, method, error, status):
    fake_jwks = Mock()
    fake_jwks.get_signing_key_from_jwt.side_effect = error
    monkeypatch.setattr(middleware, "_get_jwks_client", lambda: fake_jwks)
    # A syntactically shaped JWT with a key id; no external network or real key.
    token = jwt.encode({"sub": "synthetic-parent", "aud": "authenticated"},
                       "test-secret-not-production-only-123", algorithm="HS256",
                       headers={"kid": "synthetic-key"})
    client = TestClient(app)
    response = (client.post("/brain/auth/session", json={"token": token}) if method == "POST"
                else client.get("/brain/auth/session", headers={"Authorization": "Bearer " + token}))
    assert response.status_code == status
    assert "set-cookie" not in response.headers


def test_session_accepts_verified_token():
    token = mint_student_token("synthetic-learner")
    client = TestClient(app)
    response = client.post("/brain/auth/session", json={"token": token})
    assert response.status_code == 200
    assert response.json() == {"ok": True, "user_id": "synthetic-learner"}
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/brain/auth/session", headers={"Authorization": "Bearer " + token}).json() == {
        "ok": True, "user_id": "synthetic-learner",
    }


def test_forged_student_token_cannot_create_session():
    token = jwt.encode({"sub": "synthetic-learner", "aud": "authenticated"},
                       "unrelated-signing-key-123456789012", algorithm="HS256")
    response = TestClient(app).post("/brain/auth/session", json={"token": token})
    assert response.status_code == 401
    assert "set-cookie" not in response.headers
